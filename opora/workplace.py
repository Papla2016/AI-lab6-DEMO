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
    if u["role"] == "expert":
        out["visits"] = rows(db,"SELECT * FROM visits WHERE cid=? AND expert=? AND stage=? ORDER BY id",
                      c["id"],u["login"],c["stage"])
    elif u["role"] != "intake":
        out["visits"] = rows(db,"SELECT * FROM visits WHERE cid=? ORDER BY id",c["id"])
    if u["role"] not in WORKERS:
        return
    out["handover"] = rows(db,"SELECT * FROM handovers WHERE cid=? ORDER BY id",c["id"])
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
        SELECT d.cid,c.description,d.id,'Разобрать конфликт сообщения','manager',NULL,d.at,'Обзор','Разбор'
        FROM scope c JOIN deliveries d ON d.cid=c.id
        WHERE :role='manager' AND d.result='Конфликт' AND d.reviewed IS NULL
        UNION ALL
        SELECT t.cid,c.description,t.id,t.title,t.assignee,NULL,t.created,'Финансы','Разбор'
        FROM scope c JOIN tasks t ON t.cid=c.id
        WHERE t.resolution IS NULL AND :role IN ('manager','finance') AND t.assignee='finance'
        UNION ALL
        SELECT c.id,c.description,h.id,'Подтвердить передачу дела',h.assignee,NULL,h.at,'Задачи','К приёму'
        FROM scope c JOIN handovers h ON h.cid=c.id AND h.stage=c.stage AND h.assignee=c.owner
        WHERE h.accepted IS NULL AND c.status!='Закрыто'
        AND h.id=(SELECT max(id) FROM handovers WHERE cid=c.id)
        AND (:role='manager' OR h.assignee=:actor)
        UNION ALL
        SELECT cid,description,NULL,title,owner,due,at,tab,
          CASE WHEN NOT EXISTS(SELECT 1 FROM users u WHERE u.login=route.owner AND active)
             THEN 'Без исполнителя' ELSE state END FROM (
          SELECT id cid,description,created at,NULL due,
          CASE status WHEN 'Принято' THEN 'Проверить договор' WHEN 'Уточнение' THEN 'Уточнить условия'
            WHEN 'Покрытие' THEN 'Назначить осмотр' WHEN 'Осмотр' THEN 'Передать акт'
            WHEN 'Акт получен' THEN 'Подготовить расчёт' WHEN 'Доработка' THEN 'Доработать расчёт'
            WHEN 'Согласование' THEN 'Рассмотреть расчёт' WHEN 'Утверждено' THEN 'Проверить распределение'
            WHEN 'Отказано' THEN 'Оформить заключение' WHEN 'Оплата' THEN 'Сверить исполнение' WHEN 'Пересмотр' THEN 'Провести пересмотр' END title,
          CASE WHEN status IN ('Осмотр','Покрытие','Пересмотр') THEN 'Осмотр'
            WHEN status IN ('Акт получен','Доработка','Согласование') THEN 'Расчёт'
            WHEN status IN ('Оплата','Утверждено') THEN 'Финансы' ELSE 'Обзор' END tab,
          CASE WHEN status='Осмотр' THEN expert WHEN status='Согласование' THEN 'manager'
            WHEN status IN ('Оплата','Утверждено') THEN 'finance' ELSE owner END owner,
          CASE status WHEN 'Принято' THEN 'Новое' WHEN 'Доработка' THEN 'Возвращено'
            WHEN 'Уточнение' THEN 'Ожидание' ELSE 'В работе' END state
          FROM scope WHERE status!='Закрыто'
        ) route WHERE :role='manager' OR owner=:actor OR (:role='finance' AND owner='finance')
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


@action("handover","manager")
def handover(db,u,c,p):
    name = staff(db,c,p)
    check(name!=c["owner"] and row(db,"SELECT 1 FROM users WHERE login=? AND role='adjuster'",name),
          "Укажите другого активного урегулировщика подразделения")
    if c["stage"]>1:
        check(not row(db,"""SELECT 1 FROM calculations x JOIN decisions d ON d.calc=x.id
                          WHERE x.cid=? AND x.stage=? AND x.author=? AND d.verdict IN ('approved','declined')""",
                      c["id"],c["stage"]-1,name),
              "Сохраните независимость пересмотра")
    reason=field(p,"reason")
    tid=db.execute("""INSERT INTO handovers(cid,stage,previous,assignee,actor,at,reason)
                   VALUES(?,?,?,?,?,?,?)""",(c["id"],c["stage"],c["owner"],name,u["login"],now(),reason)).lastrowid
    db.execute("UPDATE cases SET owner=? WHERE id=?",(name,c["id"]))
    count = db.execute("UPDATE work_items SET assignee=? WHERE cid=? AND assignee=? AND completed IS NULL",
                       (name,c["id"],c["owner"])).rowcount
    return {"id":tid,"note":f"{c['owner']} → {name} · передано задач {count} · {reason}"}


@action("accept_work","adjuster")
def accept_work(db,u,c,p):
    reason=field(p,"reason")
    check(db.execute("""UPDATE handovers SET accepted=?,confirmation=?
                   WHERE id=(SELECT max(id) FROM handovers WHERE cid=? AND stage=?)
                   AND assignee=? AND accepted IS NULL""",
                     (now(),reason,c["id"],c["stage"],u["login"])).rowcount,
          "Нет передачи для подтверждения")
    return {"note":reason}


def local_time(value):
    from datetime import UTC,datetime
    try:
        dt=datetime.fromisoformat(value)
    except ValueError:
        check(False,"Укажите дату и время посещения")
    check(dt.tzinfo is not None, "Нужно смещение местного времени относительно UTC")
    try:
        return dt.astimezone(UTC).isoformat()
    except OverflowError:
        check(False,"Время вне рабочего диапазона")


def finish_visit(db,c,u,state,reason):
    db.execute("""UPDATE visits SET ended=?,ended_by=?,state=?,cancellation=?
               WHERE cid=? AND ended IS NULL""",(now(),u["login"],state,reason,c["id"]))


@action("schedule","manager","adjuster")
def schedule(db,u,c,p):
    check(c["expert"] and row(db,"SELECT 1 FROM users WHERE login=? AND active",c["expert"]),
          "Назначьте доступного эксперта")
    start,end=field(p,"start",50),field(p,"end",50)
    begin,finish=local_time(start),local_time(end)
    check(begin<finish,"Конец осмотра должен быть позднее начала")
    check(not row(db,"""SELECT 1 FROM visits WHERE expert=? AND cid!=? AND ended IS NULL
                      AND start_utc<? AND end_utc>?""",c["expert"],c["id"],finish,begin),
          "У эксперта уже запланирован осмотр на это время")
    reason=field(p,"reason")
    finish_visit(db,c,u,"Перенесён",reason)
    vid=db.execute("""INSERT INTO visits(cid,stage,expert,actor,at,start,end,start_utc,end_utc,reason,state)
                   VALUES(?,?,?,?,?,?,?,?,?,?,'Предложен')""",
                   (c["id"],c["stage"],c["expert"],u["login"],now(),start,end,begin,finish,reason)).lastrowid
    return {"id":vid,"note":f"Интервал №{vid} · {reason}"}


@action("confirm_visit","expert")
def confirm_visit(db,u,c,p):
    check(type(p.get("id")) is int and db.execute("""UPDATE visits SET confirmed=?,state='Подтверждён'
                  WHERE id=? AND cid=? AND expert=? AND state='Предложен' AND ended IS NULL""",
                 (now(),p["id"],c["id"],u["login"])).rowcount, "Интервал недоступен")
    return {"note":f"Интервал №{p['id']}"}


@action("cancel_visit","manager","adjuster","expert")
def cancel_visit(db,u,c,p):
    check(type(p.get("id")) is int and row(db,"SELECT id FROM visits WHERE cid=? AND id=? AND ended IS NULL",
                                           c["id"],p["id"]),"Интервал недоступен")
    reason=field(p,"reason")
    finish_visit(db,c,u,"Отменён",reason)
    return {"note":reason}
