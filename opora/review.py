import json

from .claims import cents, encode
from .core import action, check, day, field, now, reader, row, rows


def item(db, c, p, table):
    check(type(p.get("id")) is int, "Выберите запись")
    r = row(db, f"SELECT * FROM {table} WHERE cid=? AND id=?", c["id"], p["id"])
    check(r, "Запись не найдена в этом деле")
    return r


@action("dispute", "intake", closed=True)
def complain(db, u, c, p):
    check(
        type(p.get("calc")) is int and type(p.get("position")) is int,
        "Выберите расчёт и номер позиции",
    )
    calc = row(
        db,
        "SELECT x.* FROM calculations x JOIN decisions d ON d.calc=x.id WHERE x.cid=? AND x.id=? AND d.verdict IN ('approved','declined')",
        c["id"],
        p["calc"],
    )
    check(
        calc and 1 <= p["position"] <= len(json.loads(calc["body"])),
        "Проверьте расчёт и позицию",
    )
    db.execute(
        "INSERT INTO disputes(cid,calc,position,question,created) VALUES(?,?,?,?,?)",
        (c["id"], calc["id"], p["position"], field(p, "question"), now()),
    )


@action("finding", "adjuster", closed=True)
def finding(db, u, c, p):
    d = item(db, c, p, "disputes")
    check(
        not d["finding"]
        and u["login"]
        != row(db, "SELECT author FROM calculations WHERE id=?", d["calc"])[0],
        "Нужен независимый проверяющий",
    )
    check(
        row(db, "SELECT 1 FROM files WHERE id=? AND cid=?", field(p, "file"), c["id"]),
        "Выберите доказательство",
    )
    db.execute(
        "UPDATE disputes SET reviewer=?,finding=?,evidence=? WHERE id=?",
        (u["login"], field(p, "finding"), p["file"], d["id"]),
    )


@action("rule", "manager", closed=True)
def rule(db, u, c, p):
    d = item(db, c, p, "disputes")
    check(d["finding"] and not d["ruling"], "Требуется новый вывод")
    db.execute(
        "UPDATE disputes SET manager=?,ruling=? WHERE id=?",
        (u["login"], field(p, "ruling"), d["id"]),
    )


@action("revoke", "manager", closed=True)
def revoke(db, u, c, p):
    check(c["stage"] > 1, "Нет представителя пересмотра")
    check(
        db.execute(
            "INSERT OR IGNORE INTO revocations VALUES(?,?,?,?,?)",
            (c["id"], c["stage"], u["login"], now(), field(p, "reason")),
        ).rowcount,
        "Полномочия уже отозваны",
    )
    return {"note": field(p, "reason")}


@action("reply", "manager", "adjuster", closed=True)
def reply(db, u, c, p):
    ds = rows(
        db,
        "SELECT * FROM disputes WHERE cid=? AND response IS NULL ORDER BY id",
        c["id"],
    )
    check(ds and all(d["ruling"] for d in ds), "Сначала согласуйте каждый вопрос")
    rev = row(db, "SELECT * FROM reviews WHERE cid=? AND stage=?", c["id"], c["stage"])
    address = c["contact"]
    if p.get("to") == "Представитель":
        check(
            rev
            and rev["expires"] >= now()[:10]
            and not row(
                db,
                "SELECT 1 FROM revocations WHERE cid=? AND stage=?",
                c["id"],
                c["stage"],
            ),
            "Полномочия истекли или отозваны. Выберите заявителя",
        )
        address = rev["representative"]
    check(
        address.endswith("@example.invalid") and p.get("confirm") is True,
        "Проверьте адресата и решения",
    )
    note = field(p, "reason")
    body = "\n".join(f"Позиция {d['position']} · {d['ruling']}" for d in ds)
    lid = db.execute(
        "INSERT INTO letters(cid,stage,actor,at,address,body,kind) VALUES(?,?,?,?,?,?,?)",
        (c["id"], c["stage"], u["login"], now(), address, body, "Ответ"),
    ).lastrowid
    db.execute(
        "UPDATE disputes SET response=? WHERE cid=? AND response IS NULL",
        (lid, c["id"]),
    )
    return {"note": f"Ответ №{lid} · {address} · {note}"}


@action("recovery", "lawyer", closed=True)
def recovery(db, u, c, p):
    payment = item(db, c, p, "orders")
    amt = cents(p.get("amount"))
    check(
        payment["state"] == "Проведено" and 0 < amt <= payment["amount"]
        and not row(db, "SELECT 1 FROM bank_returns WHERE oid=?", payment["id"]),
        "Требование должно быть в пределах выплаты",
    )
    check(
        not row(db, "SELECT 1 FROM recoveries WHERE payment=?", payment["id"]),
        "Выплата уже учтена",
    )
    db.execute(
        "INSERT INTO recoveries(cid,payment,debtor,amount,basis,actor,created) VALUES(?,?,?,?,?,?,?)",
        (
            c["id"],
            payment["id"],
            field(p, "debtor"),
            amt,
            field(p, "basis"),
            u["login"],
            now(),
        ),
    )


@action("receipt", "finance", closed=True)
def receipt(db, u, c, p):
    ref = field(p, "ref")
    amount = cents(p.get("amount"))
    check(
        amount > 0 and not row(db, "SELECT 1 FROM receipts WHERE ref=?", ref),
        "Повтор документа или пустая сумма",
    )
    db.execute(
        "INSERT INTO receipts(cid,ref,amount,effective,registered,actor) VALUES(?,?,?,?,?,?)",
        (c["id"], ref, amount, day(p.get("effective")), now(), u["login"]),
    )


@action("apply_receipt", "finance", closed=True)
def apply_receipt(db, u, c, p):
    receipt = item(db, c, p, "receipts")
    claim = row(
        db,
        "SELECT * FROM recoveries WHERE id=? AND cid=?",
        field(p, "recovery"),
        c["id"],
    )
    check(
        not receipt["recovery"] and claim
        and not row(db, "SELECT 1 FROM bank_returns WHERE oid=?", claim["payment"]),
        "Нужно нераспределённое поступление и требование",
    )
    used = row(
        db, "SELECT coalesce(sum(amount),0) FROM receipts WHERE recovery=?", claim["id"]
    )[0]
    check(used + receipt["amount"] <= claim["amount"], "Превышен остаток требования")
    db.execute(
        "UPDATE receipts SET recovery=?,allocated=?,allocator=? WHERE id=?",
        (claim["id"], now(), u["login"], receipt["id"]),
    )


@action("report", "finance", "manager", "control", closed=True)
def report(db, u, c, p):
    cutoff = day(p.get("cutoff"))
    mode = field(p, "mode")
    check(mode in ("Известно тогда", "Пересчитано"), "Выберите режим")
    known = mode == "Известно тогда"
    ledger = rows(
        db,
        "SELECT * FROM ledger WHERE cid=? AND effective<=? ORDER BY id",
        c["id"],
        cutoff,
    )
    receipts = rows(
        db,
        "SELECT * FROM receipts WHERE cid=? AND effective<=? ORDER BY id",
        c["id"],
        cutoff,
    )
    returns = rows(db, """SELECT b.oid id,b.reference ref,b.amount,b.registered,b.effective
                 FROM bank_returns b JOIN orders o ON b.oid=o.id
                 WHERE o.cid=? AND b.effective<=? ORDER BY b.oid""", c["id"], cutoff)
    late = []
    totals = {"Оплачено": 0, "Поступило": 0, "Распределено": 0}
    details = []
    totals["Возвращено банком"] = 0
    for m in ledger + receipts + returns:
        is_payment = "component" in m
        is_return = not is_payment and "recovery" not in m
        title = ("Движение " if is_payment else "Возврат " if is_return else "Поступление ") + str(m["id"])
        if m["registered"][:10] > cutoff:
            late.append(title + " · регистрация " + m["registered"][:10])
            if known:
                continue
        if is_payment:
            k = m["component"]
            totals[k] = totals.get(k, 0) + m["amount"]
            if m["kind"] == "Оплата":
                totals["Оплачено"] -= m["amount"]
        elif is_return:
            totals["Возвращено банком"] += m["amount"]
        else:
            totals["Поступило"] += m["amount"]
            if m["allocated"] and (not known or m["allocated"][:10] <= cutoff):
                totals["Распределено"] += m["amount"]
            if m["allocated"] and m["allocated"][:10] > cutoff:
                late.append(title + " · распределено " + m["allocated"][:10])
        details.append(
            [
                title,
                m["effective"],
                m["registered"][:10],
                m["amount"],
                m.get("reason") or m["ref"],
            ]
        )
    body = {
        "formula": "F2 · RUB · возвраты отдельно",
        "case": c["id"],
        "rev": c["rev"],
        "totals": totals,
        "details": details,
        "late": late,
    }
    db.execute(
        "INSERT INTO reports(cid,actor,created,cutoff,mode,body) VALUES(?,?,?,?,?,?)",
        (c["id"], u["login"], now(), cutoff, mode, encode(body)),
    )
    return body


@reader
def extra(db, u, c, out):
    if u["role"] == "expert":
        return
    cid = c["id"]
    out["targets"] = rows(
        db,
        "SELECT x.id,x.stage FROM calculations x JOIN decisions d ON d.calc=x.id WHERE x.cid=? AND d.verdict IN ('approved','declined')",
        cid,
    )
    if u["role"] == "intake":
        return
    for table in ("disputes", "revocations", "recoveries", "receipts", "reports"):
        out[table] = rows(db, f"SELECT * FROM {table} WHERE cid=? ORDER BY rowid", cid)
    for rec in out["recoveries"]:
        over = row(db,"SELECT file FROM overpayments WHERE recovery=?", rec["id"])
        rec["kind"] = "Переплата" if over else "Взыскание"
        rec["file"] = over["file"] if over else None
    for rep in out["reports"]:
        rep["body"] = json.loads(rep["body"])
