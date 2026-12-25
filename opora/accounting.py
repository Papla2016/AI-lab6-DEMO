"""Financial controls on the same connection and revision as a case command."""
import json
import secrets

from . import finance
from .claims import cents, encode
from .core import action, check, field, now, reader, row, rows

REVIEW = "Сверка · расхождение обязательств и резервов"


def snapshot(db, c):
    cid = c["id"]
    calc = row(db, """SELECT CASE d.verdict WHEN 'approved' THEN x.total ELSE 0 END total FROM calculations x JOIN decisions d ON d.calc=x.id
                WHERE x.cid=? AND x.stage=? AND d.verdict IN ('approved','declined')""", cid, c["stage"])
    orders = rows(db, """SELECT amount,state FROM orders WHERE cid=? AND stage=?
                       AND component=? AND state!='Заменено'""", cid,c["stage"],finance.MAIN)
    paid = sum(o["amount"] for o in orders if o["state"] == "Проведено")
    unpaid = sum(o["amount"] for o in orders if o["state"] not in ("Проведено","Отказ"))
    commitment = calc["total"] - paid if calc else None
    reserve = finance.balance(db,c,finance.MAIN)
    issues = []
    if commitment is None:
        issues.append("Нет утверждённого решения")
    elif commitment != reserve or unpaid > commitment:
        issues.append("Не совпадают решение, резерв и ожидающие оплаты распоряжения")
    if any(o["state"] == "Отказ" for o in orders):
        issues.append("Есть отклонённое распоряжение")
    bills = rows(db, """SELECT b.*,o.state FROM bills b LEFT JOIN orders o ON o.id=b.oid
                       WHERE b.cid=? OR b.other=?""", cid,cid)
    pending = 0
    for bill in bills:
        if not bill["oid"]:
            issues.append("Не распределён счёт " + bill["ref"])
        elif bill["state"] != "Проведено":
            pending += bill["first"] if bill["cid"] == cid else bill["amount"] - bill["first"]
    if pending > (finance.balance(db,c,"Эксперт") or 0):
        issues.append("Не хватает резерва для оплаты счетов")
    if row(db, "SELECT 1 FROM amendments WHERE cid=? AND result IS NULL", cid):
        issues.append("Не проверены новые условия")
    if row(db, "SELECT 1 FROM tasks WHERE cid=? AND resolution IS NULL AND title!=?",cid,REVIEW):
        issues.append("Есть открытые замечания")
    return dict(issues=issues,paid=paid,commitment=commitment,reserve=reserve,unpaid=unpaid,bills=pending)


@action("reconcile","finance","manager")
def reconcile(db,u,c,p):
    result = snapshot(db,c)
    cid = c["id"]
    task = row(db,"SELECT id FROM tasks WHERE cid=? AND title=? AND resolution IS NULL",cid,REVIEW)
    if result["issues"] and not task:
        db.execute("INSERT INTO tasks(cid,title,assignee,created) VALUES(?,?,'finance',?)",(cid,REVIEW,now()))
    rid = db.execute("""INSERT INTO reconciliations(cid,rev,actor,at,body)
                     VALUES(?,?,?,?,?)""",(cid,c["rev"],u["login"],now(),encode(result))).lastrowid
    return {**result, "id":rid, "note":f"Сверка №{rid} · замечаний {len(result['issues'])}"}


@action("reverse","finance")
def reverse(db,u,c,p):
    check(type(p.get("id")) is int,"Выберите исходное движение")
    src = row(db,"""SELECT * FROM ledger WHERE id=? AND cid=? AND stage=?
                  AND kind='Перенос' AND amount<0""",p["id"],c["id"],c["stage"])
    check(src and not row(db, "SELECT 1 FROM reversals WHERE original=?",src["id"]),
          "Операция недоступна или уже отменена")
    pair = row(db,"""SELECT * FROM ledger WHERE operation=? AND cid=? AND stage=? AND
                   kind='Перенос' AND amount=?""",src["operation"],c["id"],c["stage"],-src["amount"])
    check(pair,"Нарушена связь проводок")
    reason = f"Отмена №{src['id']} · " + field(p,"reason")
    key = secrets.token_hex(12)
    for line in (src,pair):
        finance.movement(db,u,c,line["component"],"Сторно",-line["amount"],reason,key)
    db.execute("INSERT INTO reversals VALUES(?,?)",(src["id"],key))
    return {"note":reason}


@action("overpayment","manager",closed=True)
def overpayment(db,u,c,p):
    check(type(p.get("id")) is int,"Выберите выплату")
    o = row(db, """SELECT * FROM orders WHERE cid=? AND id=? AND state='Проведено'
                  AND allocation IS NOT NULL AND NOT EXISTS(SELECT 1 FROM bank_returns WHERE oid=orders.id)
                  AND NOT EXISTS(SELECT 1 FROM recoveries WHERE payment=orders.id)""", c["id"],p["id"])
    amount = cents(p.get("amount"))
    check(o and 0 < amount <= o["amount"],"Проверьте сумму, возвраты и требования по выплате")
    document = field(p,"file")
    check(row(db,"""SELECT 1 FROM files WHERE id=? AND cid=? AND NOT EXISTS(
                    SELECT 1 FROM file_versions WHERE previous=files.id)""",document,c["id"]),
          "Выберите актуальное основание")
    reason = field(p,"reason")
    rid = db.execute("""INSERT INTO recoveries(cid,payment,debtor,amount,basis,actor,created)
                       VALUES(?,?,?,?,?,?,?)""",(c["id"],o["id"],o["recipient"],amount,reason,u["login"],now())).lastrowid
    db.execute("INSERT INTO overpayments VALUES(?,?)",(rid,document))
    return {"id":rid, "note": f"Переплата по распоряжению №{o['id']} · требование №{rid}"}


@reader
def controls(db,u,c,out):
    if u["role"] in ("intake","expert"):
        return
    cid=c["id"]
    out["transfers"] = rows(db, """SELECT l.id,l.component source,t.component target,t.amount,
        (r.original IS NULL AND l.stage=?) reversible FROM ledger l
        JOIN ledger t ON t.operation=l.operation AND t.cid=l.cid AND t.amount>0
        LEFT JOIN reversals r ON r.original=l.id
        WHERE l.kind='Перенос' AND l.amount<0 AND l.cid=? ORDER BY l.id""",c["stage"],cid)
    out["reconciliations"] = rows(db,"SELECT * FROM reconciliations WHERE cid=? ORDER BY id",cid)
    for rec in out["reconciliations"]:
        rec["body"] = json.loads(rec["body"])
