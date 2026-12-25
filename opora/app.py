import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import exchange, finance, review, accounting  # noqa: F401 — register action handlers
from .archive import api_archive
from .intake import intake_api
from .workplace import work_api
from .claims import api_claims, latest, verified_files, verify_material
from .core import (
    ROLES,
    ROOT,
    ReadPool,
    USERS,
    actions,
    allow,
    audit,
    check,
    digest,
    getcase,
    init,
    readers,
    row,
    rows,
    summary,
    tx,
    user,
)

api = APIRouter(prefix="/api")
api.include_router(api_archive)
api.include_router(intake_api)
api.include_router(work_api)
api.include_router(api_claims)


def create(home, bank_url=None):
    @asynccontextmanager
    async def lifespan(app):
        init(app.state.home)
        app.state.readers=ReadPool(app.state.home)
        try:
            async with exchange.worker(app.state.home, app.state.bank_url):
                yield
        finally:
            app.state.readers.close()

    instance = FastAPI(title="Опора дома", lifespan=lifespan)
    instance.state.home = Path(home)
    instance.state.bank_url = bank_url

    @instance.middleware("http")
    async def protect(request, call_next):
        from time import perf_counter

        started = perf_counter()
        response = await call_next(request)
        response.headers["Server-Timing"] = (
            f"app;dur={(perf_counter() - started) * 1000:.2f}"
        )
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith("/docs"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
        return response

    instance.include_router(api)
    instance.mount("/", StaticFiles(directory=ROOT.parent / "static", html=True))
    return instance


@api.get("/health")
def health(r: Request):
    with tx(r, False) as db:
        db.execute("SELECT id FROM cases LIMIT 1").fetchone()
    return {"status": "ok", "mode": "MOCK"}


class Login(BaseModel):
    login: str = Field(max_length=32)
    password: str = Field(max_length=200)


@api.post("/login")
def login(p: Login, r: Request, response: Response):
    with tx(r) as db:
        a = row(db, "SELECT * FROM users WHERE login=? AND active=1", p.login)
        check(
            a and secrets.compare_digest(a["digest"], digest(p.password, a["salt"])),
            "Проверьте логин и пароль",
            401,
        )
        sid = secrets.token_urlsafe()
        csrf = secrets.token_urlsafe()
        db.execute(
            "DELETE FROM sessions WHERE token=? OR expires<=unixepoch()",
            (r.cookies.get("sid", ""),),
        )
        db.execute(
            "INSERT INTO sessions VALUES(?,?,?,unixepoch()+28800)", (sid, p.login, csrf)
        )
        audit(db, p.login, None, "Вход")
        response.set_cookie(
            "sid", sid, httponly=True, samesite="strict", secure=r.url.scheme == "https"
        )
        return {"csrf": csrf, "role": a["role"]}


@api.post("/logout")
def logout(r: Request, response: Response):
    with tx(r) as db:
        user(db, r)
        db.execute("DELETE FROM sessions WHERE token=?", (r.cookies.get("sid"),))
        response.delete_cookie("sid")


@api.get("/me")
def me(r: Request):
    with tx(r, False) as db:
        u = user(db, r)
        return {
            **u,
            "roles": ROLES,
            "bank_async": bool(r.app.state.bank_url),
            "paused": (r.app.state.home / "exchange.paused").exists(),
            "users": rows(db, "SELECT login,role,active FROM users")
            if u["role"] == "admin"
            else [],
        }


@api.post("/users/{login}")
def toggle(login: str, r: Request):
    with tx(r) as db:
        u = user(db, r)
        allow(u, "admin")
        check(login in USERS and login != "admin", "Недопустимый пользователь")
        db.execute("UPDATE users SET active=1-active WHERE login=?", (login,))
        db.execute("DELETE FROM sessions WHERE login=?", (login,))
        audit(db, u["login"], None, "Изменение доступа", login)


@api.get("/cases")
def queue(r: Request, q: str = ""):
    with tx(r, False) as db:
        u = user(db, r)
        if u["role"] == "admin":
            return []
        # Keep the queue bounded. The exact case lookup uses the primary key.
        allow_contact = u["role"] not in ("expert", "control")
        return [
            summary(c, u)
            for c in db.execute(
                """SELECT * FROM cases WHERE dept=? AND (? != 'expert' OR expert=?)
               AND (?='' OR instr(fold(id || ' ' || description || ' ' || status || ' ' ||
                   coalesce(property,'') || ' ' || CASE WHEN ? THEN coalesce(contact,'') ELSE '' END),?)>0)
               ORDER BY rowid DESC LIMIT 100""",
                (u["dept"], u["role"], u["login"], q, allow_contact, q.casefold()),
            )
        ]


@api.get("/registry")
def registry(
    r: Request,
    q: str = Query("", max_length=250),
    status: str = Query("", max_length=64),
    sort: str = Query("newest", pattern="^(newest|oldest|number|status)$"),
    page: int = Query(1, ge=1, le=100000),
    size: int = Query(20, ge=1, le=100),
):
    """Paged register and counts in the same access scope as the existing queue."""
    ordering = {
        "newest": "received DESC, rowid DESC",
        "oldest": "received ASC, rowid ASC",
        "number": "id ASC",
        "status": "status ASC, id ASC",
    }[sort]
    with tx(r, False) as db:
        u = user(db, r)
        allow(u, "intake", "adjuster", "expert", "manager", "finance", "control", "lawyer")
        scope = "dept=? AND (? != 'expert' OR expert=?)"
        base = (u["dept"], u["role"], u["login"])
        counts = rows(
            db, f"SELECT status, count(*) AS count FROM cases WHERE {scope} GROUP BY status ORDER BY status", *base
        )
        filtered = scope + """ AND (?='' OR status=?) AND
            (?='' OR instr(fold(id || ' ' || description || ' ' || status || ' ' ||
            coalesce(property,'') || ' ' || CASE WHEN ? THEN coalesce(contact,'') ELSE '' END),?)>0)"""
        term = q.strip().casefold()
        args = (*base, status, status, term, u["role"] not in ("expert", "control"), term)
        total = row(db, f"SELECT count(*) AS count FROM cases WHERE {filtered}", *args)["count"]
        result = db.execute(
            f"SELECT * FROM cases WHERE {filtered} ORDER BY {ordering} LIMIT ? OFFSET ?",
            (*args, size, (page - 1) * size),
        )
        return {
            "items": [summary(c, u) for c in result],
            "total": total,
            "page": page,
            "size": size,
            "scope_total": sum(c["count"] for c in counts),
            "statuses": counts,
        }


@api.get("/lookup/{cid}")
def lookup(cid: str, r: Request):
    with tx(r, False) as db:
        u = user(db, r)
        return summary(getcase(db, u, cid), u)


@api.get("/cases/{cid}")
def detail(cid: str, r: Request):
    with tx(r) as db:
        u = user(db, r)
        c = getcase(db, u, cid)
        out = summary(c, u)
        for reader in readers:
            reader(db, u, c, out)
        if u["role"] not in ("expert", "intake"):
            out["audit"] = rows(
                db, """SELECT seq,at,actor,cid,action,result,
                   CASE WHEN action='send' AND detail LIKE 'MOCK · %' THEN 'Отправка MOCK'
                        ELSE detail END AS detail FROM audit WHERE cid=? ORDER BY seq DESC""", cid
            )
            out["tasks"] = rows(
                db, "SELECT * FROM tasks WHERE cid=? ORDER BY id DESC", cid
            )
        return out


@api.post("/cases/{cid}/{op}")
def command(cid: str, op: str, p: dict, r: Request):
    actor = None
    authorized = False
    try:
        with tx(r) as db:
            u = user(db, r)
            actor = u["login"]
            c = getcase(db, u, cid)
            authorized = True
            check(op in actions, "Неизвестная операция", 404)
            fn, roles, closed = actions[op]
            allow(u, *roles)
            if u["role"] == "adjuster" and op != "complete":
                check(c["owner"] == actor, "Дело назначено другому урегулировщику", 403)
            if op == "bank":
                check(not r.app.state.bank_url and not row(db, "SELECT 1 FROM bank_queue WHERE oid=?",
                      p.get("id") if type(p.get("id")) is int else None),
                      "Результат ожидается от эмулятора", 403)
            if op == "send":
                check(not (r.app.state.home / "exchange.paused").exists(),
                      "После восстановления необходимо сверить банк", 409)
            if op == "order":
                header = r.headers.get("Idempotency-Key")
                if header is not None:
                    check(p.setdefault("intent", header) == header, "Ключи команды различаются", 409)
                replay = finance.replay_order(db, u, c, p)
                if replay:
                    return replay
            check(closed or c["status"] != "Закрыто", "Нужен пересмотр дела")
            check(c["rev"] == p.get("rev"), "Дело изменилось. Обновите карточку", 409)
            if op in ("approve", "decline", "send", "close"):
                check(
                    not row(
                        db,
                        "SELECT 1 FROM amendments WHERE cid=? AND result IS NULL",
                        cid,
                    ),
                    "Требуется разбор новых условий руководителем",
                )
            if op in ("grant_right", "send", "overpayment"):
                fid = p.get("file") if op != "send" else None
                if op == "send":
                    order = finance.find_order(db, c, p)
                    if order["allocation"]:
                        fid = finance.check_allocation(db, c, order["allocation"], order["recipient"])["file"]
                if fid is not None:
                    check(isinstance(fid, (str, int)), "Неверная ссылка на документ")
                    document = row(db, "SELECT id,sha FROM files WHERE id=? AND cid=?", fid, cid)
                    check(document, "Нужен материал дела")
                    verify_material(r.app.state.home, document)
            result = fn(db, u, c, p) or {}
            if op == "send" and r.app.state.bank_url:
                exchange.enqueue(db, c, p)
            if op in ("approve","decline"):
                verified_files(
                    db, c, r.app.state.home, latest(db, "calculations", c)["id"]
                )
            if op != "report":
                db.execute("UPDATE cases SET rev=rev+1 WHERE id=?", (cid,))
            audit(db, actor, cid, op, result.get("note", ""))
            return result
    except HTTPException as e:
        if actor and op in actions:
            with tx(r) as db:
                audit(
                    db, actor, cid if authorized else None, op, str(e.detail), "Отказ"
                )
        raise


app = create(os.getenv("OPORA_HOME", "var"), os.getenv("OPORA_MOCK_BANK"))
