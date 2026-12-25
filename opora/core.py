import hashlib
import os
import secrets
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from queue import LifoQueue, Empty

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent
ROLES = {
    "intake": "Приём",
    "adjuster": "Урегулирование",
    "expert": "Эксперт",
    "manager": "Руководитель",
    "finance": "Финансы",
    "control": "Контроль",
    "lawyer": "Юрист",
    "admin": "Администратор",
}
USERS = {k: k for k in ROLES}
USERS.update(checker="finance", reviewer="adjuster", guest="expert", north="manager")
SAMPLES = [
    ("Квартира", 260000, 15000),
    ("Дом", 180000, 10000),
    ("Склад", 80000, 0),
    ("Нежилое помещение", 420000, 25000),
]


def now():
    return datetime.now(UTC).isoformat(timespec="microseconds")


def check(ok, msg="Действие недоступно для вашей роли", code=422):
    if not ok:
        raise HTTPException(code, msg)


def allow(u, *roles):
    check(u["role"] in roles, "Недостаточно прав", 403)


def field(p, k, limit=500):
    v = p.get(k)
    check(isinstance(v, str) and 0 < len(v.strip()) <= limit, f"Проверьте поле {k}")
    return v.strip()


def day(v):
    try:
        return date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise HTTPException(422, "Некорректная дата")


def digest(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 210000)


def row(db, sql, *params):
    return db.execute(sql, params).fetchone()


def rows(db, sql, *params):
    return [dict(r) for r in db.execute(sql, params)]


def audit(db, who, cid, action, detail="", result="OK"):
    db.execute(
        "INSERT INTO audit(at,actor,cid,action,result,detail) VALUES(?,?,?,?,?,?)",
        (now(), who, cid, action, result, detail),
    )


def init(home):
    home.mkdir(exist_ok=True, parents=True)
    (home / "files").mkdir(exist_ok=True)
    with closing(sqlite3.connect(home / "base.db")) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript((ROOT / "schema.sql").read_text())
        db.execute("BEGIN IMMEDIATE")
        for login, role in USERS.items():
            if row(db, "SELECT 1 FROM users WHERE login=?", login):
                continue
            salt = secrets.token_bytes(16)
            db.execute(
                "INSERT INTO users VALUES(?,?,?,?,?,1)",
                (
                    login,
                    role,
                    "Север" if login == "north" else "Центр",
                    salt,
                    digest(os.getenv("OPORA_PASSWORD", "demo17"), salt),
                ),
            )
        for i, (name, loss, fee) in enumerate(SAMPLES, 1):
            cid = f"CL1700{i}"
            if row(db, "SELECT 1 FROM cases WHERE id=?", cid):
                continue
            db.execute(
                """INSERT INTO cases(id,dept,event,contact,description,received,event_from,event_to,owner,sample,deductible,property,created)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    cid,
                    "Центр",
                    "E" + str(i),
                    f"client{i}@example.invalid",
                    name + " · залив",
                    "2027-03-15",
                    "2027-03-14",
                    "2027-03-14",
                    "adjuster",
                    loss * 100,
                    fee * 100,
                    name,
                    now(),
                ),
            )
            audit(db, "intake", cid, "Регистрация", "Учебный пакет А.17")


class ReadPool:
    """Exclusive checkout. Each request gets a new WAL snapshot and verifies its own session."""

    def __init__(self,home,size=8):
        self.ready=LifoQueue(maxsize=size)
        url=(home/"base.db").resolve().as_uri()+"?mode=ro"
        for _ in range(size):
            db=sqlite3.connect(url,uri=True,check_same_thread=False,timeout=10)
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.create_function("fold",1,lambda text:(text or "").casefold(),deterministic=True)
            self.ready.put(db)

    @contextmanager
    def transaction(self):
        try:
            db=self.ready.get(timeout=10)
        except Empty:
            raise HTTPException(503,"Запросы к реестру заняты. Повторите позже")
        try:
            with db:
                db.execute("BEGIN")
                yield db
        finally:
            self.ready.put(db)

    def close(self):
        while not self.ready.empty():
            self.ready.get_nowait().close()


def tx(request, write=True):
    state=request.app.state
    return connect(state.home) if write else state.readers.transaction()


@contextmanager
def connect(home, write=True):
    with (
        closing(sqlite3.connect(home / "base.db", timeout=10)) as db,
        db,
    ):
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


def user(db, r):
    u = row(
        db,
        """SELECT u.login,u.role,u.dept,s.csrf FROM sessions s JOIN users u USING(login)
               WHERE token=? AND expires>unixepoch() AND active=1""",
        r.cookies.get("sid", ""),
    )
    check(u, "Войдите в систему", 401)
    if r.method != "GET":
        check(r.headers.get("X-CSRF") == u["csrf"], "Обновите сессию", 403)
    return u


def getcase(db, u, cid):
    c = row(db, "SELECT * FROM cases WHERE id=?", (cid))
    check(
        c
        and c["dept"] == u["dept"]
        and u["role"] != "admin"
        and (u["role"] != "expert" or c["expert"] == u["login"]),
        "Нет доступа к делу",
        403,
    )
    return c


def summary(c, u):
    keys = [
        "id",
        "description",
        "property",
        "status",
        "stage",
        "rev",
        "owner",
        "expert",
        "event",
        "received",
        "event_from",
        "event_to",
    ]
    if u["role"] not in ("expert", "control"):
        keys += ["contact"]
    if u["role"] not in ("expert", "intake"):
        keys += ["sample", "deductible"]
    return {k: c[k] for k in keys}


actions = {}
readers = []


def reader(f):
    readers.append(f)
    return f


def action(name, *roles, closed=False):
    def register(f):
        actions[name] = (f, roles, closed)
        return f

    return register


def change(db, c, **kwargs):
    db.execute(
        "UPDATE cases SET " + ",".join(k + "=?" for k in kwargs) + " WHERE id=?",
        (*kwargs.values(), c["id"]),
    )
