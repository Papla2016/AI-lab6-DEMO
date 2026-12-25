"""Role-scoped work lists. All totals and pages read the same SQLite snapshot."""
from datetime import date

from fastapi import APIRouter, Query, Request

from .core import (
    action, allow, check, day, field, now, reader, row, rows, tx, user,
)

work_api = APIRouter()

WORKERS = ("intake", "adjuster", "manager", "finance", "lawyer", "control")
ACCESS = {
    "tasks": WORKERS + ("expert",),
    "documents": WORKERS + ("expert",),
    "approvals": ("manager", "adjuster", "control"),
    "payments": ("manager", "finance", "control"),
    "portfolio": ("manager", "finance", "control"),
}


def staff(db, c, p):
    name = field(p, "assignee")
    worker = row(db, "SELECT role FROM users WHERE login=? AND dept=? AND active=1",
                 name, c["dept"])
    check(worker and worker["role"] in WORKERS, "Исполнитель недоступен")
    return name


@action("task", "manager", "adjuster")
def create_task(db, u, c, p):
    name = staff(db, c, p)
    due = day(p.get("due"))
    tid = db.execute(
        """INSERT INTO work_items(cid,title,assignee,due,creator,created)
           VALUES(?,?,?,?,?,?)""",
        (c["id"], field(p, "title", 200), name, due, u["login"], now()),
    ).lastrowid
    return {"id": tid, "note": f"Задача №{tid} · {name} до {due}"}


def open_item(db, c, p):
    check(type(p.get("id")) is int, "Номер задачи")
    task = row(db, "SELECT * FROM work_items WHERE cid=? AND id=? AND completed IS NULL",
               c["id"], p["id"])
    check(task, "Нет активной задачи")
    return task


@action("delegate", "manager")
def delegate(db, u, c, p):
    task = open_item(db, c, p)
    name = staff(db, c, p)
    check(task["assignee"] != name, "Выберите нового исполнителя")
    db.execute("UPDATE work_items SET assignee=? WHERE id=?", (name, task["id"]))
    return {"note": f"№{task['id']} · {task['assignee']} → {name} · " + field(p, "reason")}


@action("complete", *WORKERS)
def complete(db, u, c, p):
    task = open_item(db, c, p)
    check(task["assignee"] == u["login"], "Задача другого исполнителя", 403)
    result = field(p, "reason")
    db.execute("UPDATE work_items SET resolution=?,completed=?,completed_by=? WHERE id=?",
               (result, now(), u["login"], task["id"]))
    return {"note": f"№{task['id']} · " + result}


@reader
def assignments(db, u, c, out):
    if u["role"] not in WORKERS:
        return
    out["work"] = rows(db, """SELECT * FROM work_items WHERE cid=?
      AND (?='manager' OR assignee=? OR creator=?) ORDER BY completed IS NOT NULL,due,id""",
                       c["id"], u["role"], u["login"], u["login"])
    if u["role"] == "manager" or (u["role"] == "adjuster" and c["owner"] == u["login"]):
        out["staff"] = rows(db, """SELECT login,role FROM users
            WHERE active=1 AND dept=? AND role NOT IN ('admin','expert') ORDER BY login""", c["dept"])


# Only named parameters supplied by the session determine the permitted case set.
SCOPE = """WITH scope AS (
 SELECT c.* FROM cases c WHERE c.dept=:dept AND (:role!='expert' OR c.expert=:actor)
 AND (:start IS NULL OR c.received>=:start) AND (:end IS NULL OR c.received<=:end)
)"""

SOURCES = {
    "approvals": """SELECT c.id cid, c.description, x.id nr, x.at, x.author,
        x.total, x.gross, x.fee, c.status state FROM scope c
        JOIN calculations x ON x.cid=c.id AND x.stage=c.stage
        WHERE c.status='Согласование'
        AND x.id=(SELECT max(id) FROM calculations WHERE cid=c.id AND stage=c.stage)
        AND NOT EXISTS (SELECT 1 FROM decisions d WHERE d.calc=x.id)
        AND (:role!='adjuster' OR c.owner=:actor)""",
    "documents": """SELECT f.cid, c.description, f.id nr, f.at, f.name, f.actor, f.stage,
        upper(substr(f.kind,2)) state FROM scope c JOIN files f ON f.cid=c.id
        WHERE :role!='expert' OR (f.actor=:actor AND f.stage=c.stage)""",
    "payments": """SELECT o.cid, c.description, o.id nr, o.at, o.component, o.recipient,
        o.version, o.amount, o.state FROM scope c JOIN orders o ON o.cid=c.id""",
    "portfolio": """SELECT c.id cid, c.description, c.status state, c.received at, c.owner,
        (SELECT sum(value) FROM balances WHERE cid=c.id) reserve,
        (SELECT -sum(amount) FROM ledger WHERE cid=c.id AND kind='Оплата') paid,
        (SELECT sum(amount) FROM orders WHERE cid=c.id AND state IN
         ('Проверка','Готово','Отправлено')) pending,
        (SELECT sum(amount) FROM receipts WHERE cid=c.id) receipts,
        (SELECT sum(b.amount) FROM bank_returns b JOIN orders o ON b.oid=o.id WHERE o.cid=c.id) returned
        FROM scope c""",
    "tasks": """
        SELECT w.cid, c.description, w.id nr, w.title, w.assignee, w.due, w.created at,
          'Задачи' tab, CASE WHEN w.completed IS NOT NULL THEN 'Выполнено'
            WHEN NOT u.active THEN 'Без исполнителя'
            WHEN w.due<:today THEN 'Просрочено' ELSE 'Назначено' END state
        FROM scope c JOIN work_items w ON w.cid=c.id JOIN users u ON u.login=w.assignee
        WHERE :role='manager' OR w.assignee=:actor
        UNION ALL
        SELECT t.cid,c.description,t.id,t.title,t.assignee,NULL,t.created,'Финансы','Разбор'
        FROM scope c JOIN tasks t ON t.cid=c.id
        WHERE t.resolution IS NULL AND :role IN ('manager','finance') AND t.assignee='finance'
        UNION ALL
        SELECT cid,description,NULL,title,owner,due,at,tab,state FROM (
          SELECT id cid,description,created at,NULL due,
          CASE status WHEN 'Принято' THEN 'Проверить договор' WHEN 'Уточнение' THEN 'Уточнить условия'
            WHEN 'Покрытие' THEN 'Назначить осмотр' WHEN 'Осмотр' THEN 'Передать акт'
            WHEN 'Акт получен' THEN 'Подготовить расчёт' WHEN 'Доработка' THEN 'Доработать расчёт'
            WHEN 'Согласование' THEN 'Рассмотреть расчёт' WHEN 'Утверждено' THEN 'Проверить распределение'
            WHEN 'Оплата' THEN 'Сверить исполнение' WHEN 'Пересмотр' THEN 'Провести пересмотр' END title,
          CASE WHEN status IN ('Осмотр','Покрытие','Пересмотр') THEN 'Осмотр'
            WHEN status IN ('Акт получен','Доработка','Согласование') THEN 'Расчёт'
            WHEN status IN ('Оплата','Утверждено') THEN 'Финансы' ELSE 'Обзор' END tab,
          CASE WHEN status='Осмотр' THEN expert WHEN status='Согласование' THEN 'manager'
            WHEN status IN ('Оплата','Утверждено') THEN 'finance' ELSE owner END owner,
          CASE status WHEN 'Принято' THEN 'Новое' WHEN 'Доработка' THEN 'Возвращено'
            WHEN 'Уточнение' THEN 'Ожидание' ELSE 'В работе' END state
          FROM scope WHERE status!='Закрыто'
        ) WHERE :role='manager' OR owner=:actor OR (:role='finance' AND owner='finance')
        """,
}


@work_api.get("/work/{view}")
def register(view: str, r: Request, q: str = Query("", max_length=200),
             state: str = Query("", max_length=64), page: int = Query(1, ge=1, le=100000),
             size: int = Query(20, ge=1, le=100), start: date | None = None,
             end: date | None = None):
    with tx(r, False) as db:
        u = user(db, r)
        check(view in SOURCES, "Нет такого реестра", 404)
        allow(u, *ACCESS[view])
        check(not start or not end or start <= end, "Проверьте диапазон дат")
        args = dict(dept=u["dept"], role=u["role"], actor=u["login"], today=now()[:10],
                    start=start.isoformat() if start else None, end=end.isoformat() if end else None,
                    q=q.strip().casefold(), state=state, limit=size, offset=(page-1)*size)
        db.create_function("fold", 1, lambda x: (x or "").casefold())
        extra = {"documents": "name", "tasks": "title", "payments": "recipient",
                 "approvals": "author", "portfolio": "owner"}[view]
        base = SCOPE + ", entries AS (" + SOURCES[view] + ") "
        search = f""" FROM entries WHERE (:q='' OR instr(fold(cid || ' ' ||
            coalesce(description,'') || ' ' || coalesce({extra},'')),:q)>0)"""
        states = [dict(x) for x in db.execute(base + "SELECT state,count(*) count" + search +
                                               " GROUP BY state ORDER BY state", args)]
        filtered = search + " AND (:state='' OR state=:state)"
        totals = "count(*) total"
        if view == "portfolio":
            totals += """,coalesce(sum(reserve),0) reserve,coalesce(sum(paid),0) paid,
                coalesce(sum(pending),0) pending,coalesce(sum(receipts),0) receipts,
                coalesce(sum(returned),0) returned, count(*)-count(reserve) unestimated"""
        summary = dict(db.execute(base + "SELECT " + totals + filtered, args).fetchone())
        order = "at DESC, cid" + (", nr DESC" if view != "portfolio" else "")
        if view == "tasks":
            order = "(state='Выполнено'),(due IS NULL),due," + order
        items = [dict(x) for x in db.execute(base + "SELECT *" + filtered +
                                              " ORDER BY " + order + " LIMIT :limit OFFSET :offset", args)]
        return dict(total=summary.pop("total"), totals=summary, states=states,
                    page=page, size=size, items=items)
