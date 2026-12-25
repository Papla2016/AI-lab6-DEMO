import hashlib
import json
import secrets

from .claims import cents, check_supplement, decision, encode, latest, number, rounded, verify_exposure
from .core import (
    action,
    audit,
    change,
    check,
    day,
    field,
    getcase,
    now,
    reader,
    row,
    rows,
)

COMPONENTS = ("Возмещение", "Эксперт", "Юрист")
MAIN = COMPONENTS[0]


def balance(db, c, component):
    v = row(
        db, "SELECT value FROM balances WHERE cid=? AND component=?", c["id"], component
    )
    return v[0] if v else None


def movement(db, u, c, component, kind, amount, reason, operation=None, effective=None):
    before = balance(db, c, component)
    after = (before or 0) + amount
    check(
        after >= 0,
        f"{component}. Остаток {(before or 0) / 100:.2f} ₽, запрошено {-amount / 100:.2f} ₽",
    )
    db.execute(
        "INSERT OR REPLACE INTO balances VALUES(?,?,?)", (c["id"], component, after)
    )
    db.execute(
        """INSERT INTO ledger(cid,stage,component,kind,amount,before,after,actor,reason,effective,registered,operation)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            c["id"],
            c["stage"],
            component,
            kind,
            amount,
            before,
            after,
            u["login"],
            reason,
            effective or now()[:10],
            now(),
            operation,
        ),
    )


@action("reserve", "adjuster", "finance")
def reserve(db, u, c, p):
    comp = field(p, "component")
    check(comp in COMPONENTS, "Выберите компонент")
    target = cents(p.get("amount"))
    reason = field(p, "reason")
    movement(db, u, c, comp, "Оценка", target - (balance(db, c, comp) or 0), reason)
    return {"note": comp + " · " + reason}


@action("transfer", "finance")
def transfer(db, u, c, p):
    a, b = field(p, "source"), field(p, "target")
    check(a in COMPONENTS and b in COMPONENTS and a != b, "Выберите разные компоненты")
    reason = field(p, "reason")
    amount = cents(p.get("amount"))
    check(amount > 0, "Нужна положительная сумма")
    key = secrets.token_hex(12)
    for comp, x in ((a, -amount), (b, amount)):
        movement(db, u, c, comp, "Перенос", x, reason, key)


def route(db,c,calc,decline=False):
    previous = row(
        db,
        """SELECT coalesce(sum(x.total),0) FROM calculations x JOIN decisions d ON d.calc=x.id
                     JOIN cases c ON c.id=x.cid WHERE c.event=? AND verdict='approved' """,
        c["event"],
    )[0]
    positions=json.loads(calc["body"])
    accepted=[i for i,x in enumerate(positions,1) if x["included"] and not decline]
    excluded=[i for i in range(1,len(positions)+1) if i not in accepted]
    return {"version":"М1","event":c["event"],"role":"manager","limit":200000000,
            "previous":previous,"requested":calc["total"], "accepted":accepted,
            "excluded":excluded,"partial":bool(excluded and accepted),"property":c["property"]}


@action("approve", "manager")
def approve(db,u,c,p):
    return conclude(db,u,c,p,False)


@action("decline", "manager")
def decline(db,u,c,p):
    return conclude(db,u,c,p,True)


def conclude(db,u,c,p,decline):
    calc = latest(db, "calculations", c)
    check(calc and c["status"] == "Согласование" and not decision(db, calc),
          "Ожидается расчёт")
    check(calc["author"] != u["login"], "Автору запрещено согласование", 403)
    verify_exposure(db, c, calc)
    check_supplement(db, c, json.loads(calc["body"]))
    proof=route(db,c,calc,decline)
    check(proof["previous"] + proof["requested"] <= proof["limit"],
          "Превышен учебный лимит руководителя на событие")
    total=0 if decline else calc["total"]
    reason=field(p,"reason")
    db.execute("INSERT INTO decisions VALUES(?,?,?,?,?,?)",
        (calc["id"],u["login"],now(),"declined" if decline else "approved",
         reason,proof["version"]))
    db.execute("INSERT INTO route_history VALUES(?,?)",(calc["id"],encode(proof)))
    movement(db,u,c,MAIN,"Отказ" if decline else "Утверждение",total-(balance(db,c,MAIN) or 0),reason)
    change(db,c,status="Отказано" if decline else "Утверждено")
    return {"note":f"Расчёт №{calc['id']} · {reason}"}


def final_calc(db,c):
    calc=latest(db,"calculations",c)
    d=decision(db,calc)
    check(d and d["verdict"] in ("approved","declined"),"Нет окончательного решения")
    return calc


def approved(db, c):
    calc = latest(db, "calculations", c)
    d = decision(db, calc)
    check(d and d["verdict"] == "approved", "Нет утверждённого расчёта")
    return calc


def rights(db, c):
    return rows(db, """SELECT r.*, p.person, p.role, p.since, p.until_date, p.basis
             FROM payee_rights r JOIN participants p ON p.id=r.participant
             JOIN calculations x ON r.calc=x.id
             WHERE p.cid=x.cid AND x.cid=? AND x.stage=? ORDER BY r.id""", c["id"], c["stage"])


def valid_person(db, c, person):
    today = now()[:10]
    return (person["role"] in ("Получатель", "Выгодоприобретатель", "Представитель")
            and person["since"] <= today
            and (not person["until_date"] or person["until_date"] >= today)
            and (person["role"] != "Представитель" or (
                person["until_date"] and not row(db, "SELECT 1 FROM revocations WHERE cid=? AND stage=?",
                                               c["id"], c["stage"]))))


@action("grant_right", "manager")
def grant_right(db, u, c, p):
    calc = approved(db, c)
    person = row(db, "SELECT * FROM participants WHERE cid=? AND id=?",
                 c["id"], field(p, "participant"))
    check(person and valid_person(db, c, person), "Нет действующего полномочия на получение")
    document = field(p, "file")
    check(row(db, """SELECT 1 FROM attachments_checked a JOIN files f ON f.id=a.document
                     WHERE a.calc=? AND a.document=? AND f.cid=?""",
              calc["id"], document, c["id"]), "Нужен проверенный документ этого расчёта")
    share = number(p.get("share"), 1)
    check(share > 0, "Доля должна быть положительной")
    active = [r for r in rights(db, c) if not r["revoked"] and r["calc"] == calc["id"]]
    check(not any(r["person"] == person["person"] for r in active), "Право уже подтверждено")
    check(share + sum(number(r["share"]) for r in active) <= 1, "Сумма прав превысит 100%")
    rid = db.execute("""INSERT INTO payee_rights(calc,participant,file,share,actor,at,reason)
                        VALUES(?,?,?,?,?,?,?)""",
                     (calc["id"], person["id"], document, str(share), u["login"], now(),
                      field(p, "reason"))).lastrowid
    return {"id": rid, "note": f"Право №{rid} · расчёт №{calc['id']}"}


@action("revoke_right", "manager", closed=True)
def revoke_right(db, u, c, p):
    check(type(p.get("id")) is int, "Номер права")
    check(db.execute("""UPDATE payee_rights SET revoked=?,revoked_by=?,revocation=?
                        WHERE id=? AND revoked IS NULL AND calc IN
                        (SELECT id FROM calculations WHERE cid=? AND stage=?)""",
                     (now(), u["login"], field(p, "reason"), p["id"], c["id"], c["stage"])).rowcount,
          "Нет действующего права")
    return {"note": f"Отозвано право №{p['id']}"}


def require_right(db, c, calc, name, share, rid):
    right = next((r for r in rights(db, c) if str(r["id"]) == str(rid)), None)
    check(right and right["calc"] == calc and right["person"] == name
          and number(right["share"]) == share and not right["revoked"]
          and valid_person(db, c, right),
          "Право получателя отсутствует, отозвано или не соответствует доле")
    return right


def check_allocation(db, c, allocation, recipient):
    a = row(db, """SELECT a.*, ar.entitlement FROM allocations a
                   JOIN allocation_rights ar ON ar.allocation=a.id WHERE a.id=?""", allocation)
    check(a and a["recipient"] == recipient and a["calc"] == approved(db, c)["id"],
          "Распределение без подтверждённого основания. Требуется разбор")
    return require_right(db, c, a["calc"], recipient, number(a["share"]), a["entitlement"])


@action("allocate", "finance")
def allocate(db, u, c, p):
    calc = approved(db, c)
    check(
        not row(db, "SELECT 1 FROM allocations WHERE calc=?", calc["id"]),
        "Уже распределено",
    )
    parts = p.get("parts")
    check(isinstance(parts, list) and 1 <= len(parts) <= 10, "Нужны получатели")
    shares = []
    for part in parts:
        check(isinstance(part, dict), "Неверная доля")
        shares.append(number(part.get("share"), 1))
    check(sum(shares) == 1 and min(shares) > 0, "Подтвердите ровно 100% обязательства")
    amounts = [rounded(s * calc["total"]) for s in shares]
    diff = calc["total"] - sum(amounts)
    check(
        not diff or p.get("confirm") is True,
        f"Подтвердите остаток последнему получателю {diff} коп.",
    )
    amounts[-1] += diff
    names = set()
    for part, amt, share in zip(parts, amounts, shares):
        name = field(part, "recipient", 100)
        check(
            name not in names and amt > 0,
            "Нужны разные получатели с положительной суммой",
        )
        names.add(name)
        right = require_right(db, c, calc["id"], name, share, part.get("right"))
        aid = db.execute(
            "INSERT INTO allocations(calc,recipient,basis,share,amount,actor) VALUES(?,?,?,?,?,?)",
            (calc["id"], name, right["basis"], str(share), amt, u["login"]),
        ).lastrowid
        db.execute("INSERT INTO allocation_rights VALUES(?,?)", (aid, right["id"]))
    return {"amounts": amounts, "note": f"Остаток последней доле {diff} коп."}


def find_order(db, c, p):
    check(type(p.get("id")) is int, "Нужен номер распоряжения")
    o = row(
        db,
        "SELECT * FROM orders WHERE id=? AND cid=? AND stage=?",
        p["id"],
        c["id"],
        c["stage"],
    )
    check(o, "Распоряжение недоступно")
    if o["allocation"]:
        check_allocation(db, c, o["allocation"], o["recipient"])
    return o


def issue(
    db,
    u,
    c,
    amt,
    recipient,
    account,
    aid,
    component=MAIN,
    prev=None,
    reason="По утверждённому расчёту",
):
    check(
        account.startswith("TEST-") and 5 < len(account) <= 50 and account.isprintable(),
        "Нужна учебная ссылка TEST-…",
    )
    oid = db.execute(
        """INSERT INTO orders(cid,stage,allocation,component,amount,recipient,account,creator,previous,version,state,op,reason,at)
                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            c["id"],
            c["stage"],
            aid,
            component,
            amt,
            recipient,
            account,
            u["login"],
            prev["id"] if prev else None,
            prev["version"] + 1 if prev else 1,
            "Проверка",
            secrets.token_hex(12),
            reason,
            now(),
        ),
    ).lastrowid
    return {"id": oid, "note": f"Распоряжение №{oid}"}


def order_intent(p):
    key = field(p, "intent", 100)
    payload = [field(p, "allocation"), cents(p.get("amount")), field(p, "account")]
    return key, hashlib.sha256(encode(payload).encode()).hexdigest()


def replay_order(db, u, c, p):
    key, fingerprint = order_intent(p)
    old = row(db, "SELECT * FROM order_intents WHERE intent=?", key)
    if not old:
        return None
    check(old["actor"] == u["login"] and old["cid"] == c["id"],
          "Идентификатор команды уже использован", 409)
    if old["fingerprint"] != fingerprint:
        audit(db, u["login"], c["id"], "Конфликт распоряжения",
              old["fingerprint"] + " / " + fingerprint, "Конфликт")
        # No writes precede replay detection. Preserve the two fingerprints.
        db.commit()
        check(False, "С тем же ключом изменены данные. Сверьте распоряжение", 409)
    oid = old["oid"]
    audit(db, u["login"], c["id"], "Повтор создания распоряжения", f"№{oid}")
    return {"id": oid, "note": f"Распоряжение №{oid}"}


@action("order", "finance")
def order(db, u, c, p):
    a = row(
        db,
        "SELECT * FROM allocations WHERE id=? AND calc=?",
        field(p, "allocation"),
        approved(db, c)["id"],
    )
    check(a, "Выберите подтверждённую долю")
    check_allocation(db, c, a["id"], a["recipient"])
    used = row(
        db,
        "SELECT coalesce(sum(amount),0) FROM orders WHERE allocation=? AND state NOT IN ('Заменено','Отказ')",
        a["id"],
    )[0]
    check(
        not row(
            db, "SELECT 1 FROM orders WHERE allocation=? AND state='Отказ'", a["id"]
        ),
        "Замените отклонённое распоряжение",
    )
    amt = cents(p.get("amount"))
    check(
        0 < amt <= a["amount"] - used,
        "Превышен доступный остаток доли или неверная сумма",
    )
    result = issue(db, u, c, amt, a["recipient"], field(p, "account"), a["id"])
    key, fingerprint = order_intent(p)
    db.execute("INSERT INTO order_intents VALUES(?,?,?,?,?)",
               (key, u["login"], c["id"], fingerprint, result["id"]))
    return result


@action("replace", "finance")
def replace(db, u, c, p):
    o = find_order(db, c, p)
    check(o["state"] in ("Проверка", "Готово", "Отказ"), "Замена недоступна")
    account = field(p, "account")
    check(o["account"] != account, "Укажите новые реквизиты")
    db.execute("UPDATE orders SET state='Заменено' WHERE id=?", (o["id"],))
    result = issue(
        db,
        u,
        c,
        o["amount"],
        o["recipient"],
        account,
        o["allocation"],
        o["component"],
        prev=o,
        reason=field(p, "reason"),
    )
    db.execute("UPDATE bills SET oid=? WHERE oid=?", (result["id"], o["id"]))
    return result


@action("verify", "finance")
def verify(db, u, c, p):
    o = find_order(db, c, p)
    check(o["state"] == "Проверка", "Не требуется проверка")
    check(o["creator"] != u["login"], "Нужен независимый финансовый специалист", 403)
    db.execute(
        "UPDATE orders SET state='Готово',verifier=? WHERE id=?", (u["login"], o["id"])
    )
    return {"note": "№" + str(o["id"])}


@action("send", "finance")
def send(db, u, c, p):
    o = find_order(db, c, p)
    check(o["state"] in ("Готово", "Отправлено") and not deferred(db,o["id"]), "Отправка недоступна")
    db.execute(
        "UPDATE orders SET state='Отправлено',sent=coalesce(sent,?) WHERE id=?",
        (now(), o["id"]),
    )
    if o["allocation"]:
        change(db, c, status="Оплата")
    return {"key": o["op"], "note": f"MOCK · распоряжение №{o['id']}"}


def dispute(db, c, oid, reason):
    title = f"Распоряжение №{oid} · " + reason
    if not row(
        db,
        "SELECT 1 FROM tasks WHERE cid=? AND title=? AND resolution IS NULL",
        c["id"],
        title,
    ):
        db.execute(
            "INSERT INTO tasks(cid,title,assignee,created) VALUES(?,?,'finance',?)",
            (c["id"], title, now()),
        )
    return {"note": title, "conflict": True}


@action("resolve", "finance")
def resolve(db, u, c, p):
    from .accounting import REVIEW,snapshot
    check(type(p.get("id")) is int, "Номер задачи")
    task = row(db, "SELECT title FROM tasks WHERE id=? AND cid=?",p["id"],c["id"])
    if task and task["title"] == REVIEW:
        check(not snapshot(db,c)["issues"],"Сначала устраните расхождения сверки")
    if task and task["title"].endswith(DEFERRED):
        check(not row(db,"""SELECT 1 FROM orders o JOIN messages m ON m.oid=o.id
                   WHERE o.cid=? AND o.state='Отправлено' AND m.result=?""", c["id"],DEFERRED),
              "Сначала отразите подтверждённую оплату")
    check(
        db.execute(
            "UPDATE tasks SET resolution=? WHERE id=? AND cid=? AND assignee='finance' AND resolution IS NULL",
            (field(p, "reason"), p["id"], c["id"]),
        ).rowcount,
        "Нет открытой задачи",
    )
    return {"note": field(p, "reason")}



DEFERRED = "Недостаточно резерва для подтверждённой оплаты"


def deferred(db, oid):
    return row(db, "SELECT 1 FROM messages WHERE oid=? AND result=?",oid,DEFERRED)


def post_payment(db,u,c,o,ref,effective):
    amount = o["amount"]
    bill = row(db, "SELECT * FROM bills WHERE oid=?", o["id"])
    parts = [(c, amount)]
    if bill:
        other = getcase(db, u, bill["other"])
        parts = [(c, bill["first"]), (other, amount - bill["first"])]
    if any(
        (balance(db, target, o["component"]) or 0) < part for target, part in parts
    ):
        return False
    for target, part in parts:
        movement(
            db, u, target, o["component"], "Оплата", -part, ref, o["op"], effective
        )
        if target["id"] != c["id"]:
            change(db, target, rev=target["rev"] + 1)
            audit(db, u["login"], target["id"], "Оплата счёта", ref)
    return True


@action("post_confirmed","finance")
def post_confirmed(db,u,c,p):
    check(type(p.get("id")) is int,"Выберите подтверждение")
    reason=field(p,"reason")
    m = row(db,"SELECT * FROM messages WHERE id=? AND result=?",p["id"],DEFERRED)
    check(m,"Не найдено отложенное подтверждение")
    o = row(db,"SELECT * FROM orders WHERE id=? AND cid=? AND state='Отправлено'",m["oid"],c["id"])
    oid, version, amount, currency, result, effective, _ = json.loads(m["payload"])
    check(o and (oid,version,amount,currency,result)==(o["id"],str(o["version"]),o["amount"],"RUB","Проведено"),
          "Подтверждение уже проведено или не соответствует документу")
    check(post_payment(db,u,c,o,m["reference"],effective),DEFERRED)
    db.execute("UPDATE orders SET state='Проведено',paid=? WHERE id=?",(effective,oid))
    # Continue polling at the saved event cursor. Never retransmit a confirmed order.
    db.execute("""UPDATE bank_queue SET state='Принято банком',retry_at=0,error=NULL
                  WHERE oid=? AND accepted AND state='Разбор'""",(oid,))
    return {"note":f"Учтено подтверждение №{m['id']} · {reason}"}


@action("bank", "finance", closed=True)
def bank(db, u, c, p):
    check(type(p.get("id")) is int, "Нужен номер распоряжения")
    o = row(db, "SELECT * FROM orders WHERE cid=? AND id=?", c["id"], p["id"])
    check(o, "Распоряжение недоступно")
    ref = field(p, "reference", 80)
    state = field(p, "result")
    check(state in ("Проведено", "Отказ", "Возврат"), "Неизвестный ответ")
    amount = cents(p.get("amount"))
    currency = field(p, "currency")
    version = field(p, "version")
    effective = day(p.get("effective"))
    reason = field(p, "reason") if state == "Отказ" else ""
    body = encode([o["id"], version, amount, currency, state, effective, reason])
    prev = row(db, "SELECT * FROM messages WHERE reference=?", ref)
    if prev and prev["payload"] == body:
        return {"duplicate": True, "note": "Повтор · " + prev["result"]}
    valid = amount == o["amount"] and currency == "RUB" and version == str(o["version"])
    if (state == "Возврат" and valid and not prev and o["state"] == "Проведено"
        and not row(db, "SELECT 1 FROM bank_returns WHERE oid=?", o["id"])):
        db.execute("INSERT INTO bank_returns VALUES(?,?,?,?,?)", (o["id"], amount, ref, effective, now()))
        db.execute("INSERT INTO messages(reference,oid,payload,result,at) VALUES(?,?,?,?,?)",
                   (ref, o["id"], body, state, now()))
        result = dispute(db, c, o["id"], "Возврат банка · проверить дальнейшее решение")
        return {"note": result["note"]}
    if prev or not valid or o["state"] != "Отправлено" or state == "Возврат" or deferred(db,o["id"]):
        result = "Противоречие или несовпадение данных"
        db.execute(
            "INSERT INTO messages(reference,oid,payload,result,at) VALUES(?,?,?,?,?)",
            (None if prev else ref, o["id"], body, result + " · " + ref, now()),
        )
        return dispute(db, c, o["id"], result)
    if state == "Проведено":
        if not post_payment(db,u,c,o,ref,effective):
            result = DEFERRED
            db.execute(
                "INSERT INTO messages(reference,oid,payload,result,at) VALUES(?,?,?,?,?)",
                (ref, o["id"], body, result, now()),
            )
            return dispute(db, c, o["id"], result)
    db.execute(
        "INSERT INTO messages(reference,oid,payload,result,at) VALUES(?,?,?,?,?)",
        (ref, o["id"], body, state, now()),
    )
    db.execute(
        "UPDATE orders SET state=?,paid=? WHERE id=?",
        (state, effective if state == "Проведено" else None, o["id"]),
    )
    return {"note": f"MOCK · №{o['id']} · {state} {reason}"}


@action("close", "adjuster")
def close(db, u, c, p):
    calc = final_calc(db,c)
    obligation = calc["total"] if decision(db,calc)["verdict"]=="approved" else 0
    cid = c["id"]
    check(not row(db,"""SELECT 1 FROM bank_queue q JOIN orders o ON o.id=q.oid
                    LEFT JOIN bills b ON b.oid=o.id
                    WHERE (o.cid=? OR b.other=?) AND q.state!='Завершено'""",cid,cid),
          "Обмен с банком ещё не завершён")
    check(
        not row(
            db,
            "SELECT 1 FROM bills b LEFT JOIN orders o ON o.id=b.oid WHERE (b.cid=? OR b.other=?) AND (o.id IS NULL OR state!='Проведено')",
            cid,
            cid,
        ),
        "Не распределён или не оплачен общий счёт эксперта",
    )
    check(
        not row(db, "SELECT 1 FROM disputes WHERE cid=? AND response IS NULL", cid),
        "Остались обращения без ответа",
    )
    check(
        not c["expert"]
        and not row(db, "SELECT 1 FROM work_items WHERE cid=? AND completed IS NULL", cid)
        and not row(db, "SELECT 1 FROM tasks WHERE cid=? AND resolution IS NULL", cid),
        "Остались открытые задачи",
    )
    check(
        not row(
            db,
            "SELECT 1 FROM orders WHERE cid=? AND state NOT IN ('Проведено','Заменено')",
            cid,
        ),
        "Не все распоряжения исполнены",
    )
    check(
        not row(db, "SELECT 1 FROM balances WHERE cid=? AND value>0", cid),
        "Остался резерв",
    )
    paid = row(
        db,
        "SELECT coalesce(sum(amount),0) FROM orders WHERE cid=? AND stage=? AND component=? AND state='Проведено'",
        cid,
        c["stage"],
        MAIN,
    )[0]
    check(paid == obligation, "Не погашено обязательство")
    db.execute(
        "INSERT INTO closings VALUES(?,?,?,?,?,?)",
        (cid, c["stage"], now(), u["login"], field(p, "reason"), paid),
    )
    change(db, c, status="Закрыто")


@reader
def financial(db, u, c, out):
    if u["role"] in ("expert", "intake"):
        return
    cid = c["id"]
    if u["role"] in ("manager","control") and c["status"]=="Согласование":
        calc=latest(db,"calculations",c)
        if calc:
            out["route_preview"]=route(db,c,calc)
    out["rights"] = rights(db, c)
    for right in out["rights"]:
        right["valid"] = bool(not right["revoked"] and valid_person(db, c, right))
    out["bills"] = rows(
        db,
        "SELECT b.*,o.state FROM bills b LEFT JOIN orders o ON o.id=b.oid WHERE b.cid=? OR b.other=?",
        cid,
        cid,
    )
    fields = {
        "balances": "cid,component,value",
        "ledger": "id,cid,stage,component,kind,amount,before,after,actor,reason,effective,registered",
        "orders": ("id,cid,stage,allocation,component,amount,recipient,creator,verifier,"
                   "previous,version,state,reason,at,sent,paid"),
        "closings": "cid,stage,at,actor,conclusion,paid",
        "reviews": "id,cid,stage,actor,at,question,reviewer,file,representative,expires",
        "letters": "id,cid,stage,actor,at,address,body,kind",
    }
    if u["role"] == "finance":
        fields["orders"] += ",account"
    for table, columns in fields.items():
        out[table] = rows(db, f"SELECT {columns} FROM {table} WHERE cid=? ORDER BY rowid", cid)
    out["allocations"] = rows(
        db,
        "SELECT * FROM allocations WHERE calc IN (SELECT id FROM calculations WHERE cid=? AND stage=?)",
        cid,
        c["stage"],
    )
    out["exchange"] = rows(db, """SELECT q.oid,q.scenario,q.state,q.attempts,q.last_attempt,
                                 q.error,q.processed FROM bank_queue q JOIN orders o ON o.id=q.oid
                                 WHERE o.cid=? ORDER BY q.oid""", cid)
    out["returns"] = rows(db, """SELECT b.* FROM bank_returns b JOIN orders o ON o.id=b.oid
                                WHERE o.cid=? ORDER BY b.oid""", cid)
    out["messages"] = rows(
        db,
        "SELECT id,reference,oid,result,at FROM messages WHERE oid IN (SELECT id FROM orders WHERE cid=?)",
        cid,
    )
    sent = {o["id"] for o in out["orders"] if o["state"]=="Отправлено"}
    out["deferred"]=[m for m in out["messages"] if m["oid"] in sent and m["result"] == DEFERRED]
    if u["role"] == "finance" and out["orders"]:
        audit(db, u["login"], cid, "Просмотр учебных реквизитов")


@action("bill", "finance")
def bill(db, u, c, p):
    other = getcase(db, u, field(p, "other"))
    check(
        other["id"] != c["id"] and other["status"] != "Закрыто",
        "Нужно другое открытое дело",
    )
    ref = field(p, "ref")
    check(not row(db, "SELECT 1 FROM bills WHERE ref=?", ref), "Счёт уже принят")
    amt = cents(p.get("amount"))
    check(amt > 0, "Нужна положительная сумма")
    db.execute(
        "INSERT INTO bills(ref,cid,other,amount,actor,created) VALUES(?,?,?,?,?,?)",
        (ref, c["id"], other["id"], amt, u["login"], now()),
    )
    change(db, other, rev=other["rev"] + 1)
    audit(db, u["login"], other["id"], "Получен общий счёт", ref)
    return {"note": ref}


@action("split_bill", "manager")
def split_bill(db, u, c, p):
    check(type(p.get("id")) is int, "Нужен номер счёта")
    b = row(
        db, "SELECT * FROM bills WHERE cid=? AND id=? AND oid IS NULL", c["id"], p["id"]
    )
    check(b, "Нет счёта для распределения")
    first = cents(p.get("first"))
    check(0 < first < b["amount"], "Укажите долю первого дела в рублях")
    other = getcase(db, u, b["other"])
    check(other["status"] != "Закрыто", "Связанное дело закрыто")
    rule = field(p, "rule")
    for target, part in ((c, first), (other, b["amount"] - first)):
        movement(db, u, target, "Эксперт", "Счёт", part, b["ref"] + " · " + rule)
    out = issue(
        db,
        u,
        c,
        b["amount"],
        "Эксперт",
        "TEST-EXPERT",
        None,
        "Эксперт",
        reason=b["ref"],
    )
    db.execute(
        "UPDATE bills SET first=?,rule=?,approver=?,oid=? WHERE id=?",
        (first, rule, u["login"], out["id"], b["id"]),
    )
    change(db, other, rev=other["rev"] + 1)
    audit(db, u["login"], other["id"], "Распределён счёт", rule)
    return out


@action("reopen", "manager", closed=True)
def reopen(db, u, c, p):
    check(c["status"] == "Закрыто", "Дело уже открыто")
    reviewer = field(p, "reviewer")
    check(
        row(
            db,
            "SELECT 1 FROM users WHERE role='adjuster' AND login=? AND active AND dept=?",
            reviewer,
            c["dept"],
        )
        and reviewer != final_calc(db, c)["author"],
        "Назначьте независимого проверяющего",
    )
    f = row(
        db,
        """SELECT f.* FROM files f JOIN closings x ON x.stage=f.stage AND x.cid=f.cid
             WHERE f.cid=? AND f.id=? AND f.stage=? AND f.actor IN (SELECT login FROM users WHERE role='intake') AND f.at>=x.at""",
        c["id"],
        field(p, "file"),
        c["stage"],
    )
    check(f, "Выберите новое доказательство, принятое оператором после закрытия")
    rep = field(p, "representative")
    check(
        rep.endswith("@example.invalid"),
        "Укажите учебный адрес представителя на example.invalid",
    )
    expires = day(p.get("expires"))
    check(expires >= now()[:10], "Полномочия истекли")
    db.execute(
        "INSERT INTO reviews(cid,stage,actor,at,question,reviewer,file,representative,expires) VALUES(?,?,?,?,?,?,?,?,?)",
        (
            c["id"],
            c["stage"] + 1,
            u["login"],
            now(),
            field(p, "reason"),
            reviewer,
            f["id"],
            rep,
            expires,
        ),
    )
    change(db, c, stage=c["stage"] + 1, status="Пересмотр", owner=reviewer)
    return {"note": field(p, "reason")}


@action("letter", "adjuster", "manager", closed=True)
def letter(db, u, c, p):
    conclusion = row(
        db, "SELECT * FROM closings WHERE cid=? AND stage=?", c["id"], c["stage"]
    )
    check(
        conclusion and p.get("confirm") is True, "Проверьте текст заключения и адресата"
    )
    address = field(p, "address")
    check(
        address == c["contact"] and address.endswith("@example.invalid"),
        "Только контакт дела на example.invalid",
    )
    paid = row(
        db,
        "SELECT coalesce(sum(amount),0) FROM orders WHERE cid=? AND state='Проведено' AND component=?",
        c["id"],
        MAIN,
    )[0]
    body = (
        f"{conclusion['conclusion']} · Выплачено всего {paid // 100}.{paid % 100:02d} ₽"
    )
    db.execute(
        "INSERT INTO letters(cid,stage,actor,at,address,body,kind) VALUES(?,?,?,?,?,?,?)",
        (c["id"], c["stage"], u["login"], now(), address, body, "Итог"),
    )
    return {"note": "Журнал доставки · " + address}
