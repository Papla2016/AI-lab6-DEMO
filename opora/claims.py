import hashlib
import json
import secrets
import unicodedata
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

from fastapi import APIRouter, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from .core import (
    action,
    allow,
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
    tx,
    user,
)

api_claims = APIRouter()


def number(value, maximum=1000000000):
    try:
        n = Decimal(str(value))
        check(
            n.is_finite() and 0 <= n <= maximum and n.as_tuple().exponent >= -8,
            "Число вне допустимого диапазона",
        )
        return n
    except InvalidOperation:
        raise HTTPException(422, "Введите число")


def cents(value):
    v = number(value) * 100
    check(v == int(v), "Допустимы только копейки")
    return int(v)


def rounded(v):
    return int(v.to_integral_value(rounding=ROUND_HALF_UP))


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def latest(db, table, c):
    return row(
        db,
        f"SELECT * FROM {table} WHERE cid=? AND stage=? ORDER BY id DESC",
        c["id"],
        c["stage"],
    )


def decision(db, calc):
    if calc:
        return row(db, "SELECT * FROM decisions WHERE calc=?", calc["id"])


def editable(db, c):
    d = decision(db, latest(db, "calculations", c))
    check(
        not d or d["verdict"] not in ("approved","declined"), "Уже утверждено. Требуется отдельный этап"
    )


@api_claims.post("/cases")
def register(p: dict, r: Request):
    with tx(r) as db:
        u = user(db, r)
        allow(u, "intake")
        contact = field(p, "contact", 120)
        description = field(p, "description")
        received = day(p.get("received"))
        start = day(p["start"]) if p.get("start") else None
        end = day(p["end"]) if p.get("end") else start
        check(not end or start and end >= start, "Проверьте интервал события")
        ext = field(p, "external", 80)
        source = "operator"
        data = [contact, " ".join(description.split()), received, start, end]
        raw = hashlib.sha256(encode(p).encode()).hexdigest()
        h = hashlib.sha256(encode(data).encode()).hexdigest()
        old = row(db, "SELECT * FROM inbound WHERE source=? AND ext=?", source, ext)
        if old:
            if old["hash"] == h:
                return {"id": old["cid"], "duplicate": True}
            audit(
                db,
                u["login"],
                old["cid"],
                "Конфликт источника",
                old["raw"] + " / " + raw,
                "Конфликт",
            )
            db.commit()
            raise HTTPException(
                409, "Изменилось содержание сообщения. Дело сохранено без замены"
            )
        cid = "CL" + secrets.token_hex(4).upper()
        db.execute(
            """INSERT INTO cases(id,dept,event,contact,description,received,event_from,event_to,owner,created)
                    VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (cid, u["dept"], "E-" + cid, *data, "adjuster", now()),
        )
        db.execute("INSERT INTO inbound VALUES(?,?,?,?,?)", (source, ext, h, raw, cid))
        audit(db, u["login"], cid, "Регистрация", source + " · " + ext)
        return {"id": cid}


def contract_mock(c, key):
    if key in ["OFFLINE", "UNKNOWN", "INCOMPLETE"]:
        return {
            "OFFLINE": "Сбой сервиса",
            "UNKNOWN": "Не найдено",
            "INCOMPLETE": "Неполные условия",
        }[key]
    if key != "P-" + c["id"]:
        return "Не найдено"
    return {
        "number": key,
        "version": "А.17/1",
        "source": "Договоры • MOCK",
        "start": "2027-01-01",
        "end": "2027-12-31",
        "objects": ["Помещение", "Имущество"],
        "risk": "Залив",
        "limit": 90000000,
        "used": 0,
        "deductible": c["deductible"] if c["deductible"] is not None else 1500000,
        "type": "Безусловная",
        "beneficiary": "Собственник " + c["id"],
    }


@action("link_event", "manager")
def link_event(db, u, c, p):
    check(not row(db, "SELECT 1 FROM case_contracts WHERE cid=?", c["id"]),
          "Событие зафиксировано договорным снимком")
    source = getcase(db, u, field(p, "source"))
    check(c["event"] != source["event"], "Дела уже относятся к одному событию")
    check(source["event_from"] and c["event_from"]
          and c["event_from"] <= source["event_to"] and source["event_from"] <= c["event_to"],
          "Сначала уточните пересечение дат событий")
    reason = field(p, "reason")
    db.execute("""INSERT INTO event_history(cid,source,previous,current,actor,reason,at)
                  VALUES(?,?,?,?,?,?,?)""",
               (c["id"], source["id"], c["event"], source["event"], u["login"], reason, now()))
    change(db, c, event=source["event"])
    audit(db, u["login"], source["id"], "Связано дело", c["id"])
    return {"note": f"{c['event']} → {source['event']} · {reason}"}


@action("unlink_event", "manager")
def unlink_event(db, u, c, p):
    check(not row(db,"SELECT 1 FROM case_contracts WHERE cid=?",c["id"]),
          "Событие зафиксировано договорным снимком")
    link=row(db,"SELECT * FROM event_history WHERE cid=? ORDER BY id DESC", c["id"])
    check(link,"Нет связи для отделения")
    original=row(db,"SELECT previous FROM event_history WHERE cid=? ORDER BY id",c["id"])[0]
    check(c["event"]!=original,"Нет связи для отделения")
    reason=field(p,"reason")
    db.execute("""INSERT INTO event_history(cid,source,previous,current,actor,reason,at)
                  VALUES(?,?,?,?,?,?,?)""",
               (c["id"],link["source"],c["event"],original,u["login"],reason,now()))
    change(db,c,event=original)
    audit(db,u["login"],link["source"],"Отделено дело",c["id"])
    return {"note":f"{c['event']} → {original} · {reason}"}


def shared_conditions(db, c, key):
    # Reuse the confirmed terms, not another claimant's analysis or decision.
    snap = row(db, """SELECT p.body FROM case_contracts p JOIN cases s ON p.cid=s.id
        WHERE s.event=? AND s.dept=? AND p.number=? ORDER BY p.at LIMIT 1""",
               c["event"], c["dept"], key)
    check(snap, "Нет подтверждённого договора по этому событию и подразделению")
    terms = json.loads(snap["body"])
    return {k: terms[k] for k in ("number", "version", "source", "start", "end",
                                 "objects", "risk", "limit", "used", "deductible",
                                 "type", "beneficiary")}


def exposure(db, c):
    contract = row(db, "SELECT number,body FROM case_contracts WHERE cid=?", c["id"])
    terms = json.loads(contract["body"])
    prior = row(db, """SELECT coalesce(sum(CASE WHEN s.event=? THEN x.gross ELSE 0 END),0) gross,
          coalesce(sum(x.total),0) committed FROM calculations x
          JOIN decisions d ON d.calc=x.id JOIN cases s ON s.id=x.cid
          JOIN case_contracts p ON p.cid=s.id WHERE p.number=? AND d.verdict='approved'""",
                c["event"], contract["number"])
    return {"number": contract["number"], "prior_gross": prior["gross"],
            "committed": prior["committed"] + terms["used"], "ceiling": terms["limit"],
            "remaining_fee": max(0, terms["deductible"] - prior["gross"])}


def priced(gross, limits):
    fee = min(gross, limits["remaining_fee"])
    return fee, min(gross - fee, max(0, limits["ceiling"] - limits["committed"]))


def verify_exposure(db, c, calc):
    current = exposure(db, c)
    original = row(db, "SELECT * FROM exposure WHERE calc=?", calc["id"])
    check((not original or all(original[k] == v for k, v in current.items()))
          and priced(calc["gross"], current) == (calc["fee"], calc["total"]),
          "Изменились обязательства по договору. Нужен новый расчёт", 409)


@action("policy", "adjuster")
def policy(db, u, c, p):
    check(
        not row(db, "SELECT 1 FROM case_contracts WHERE cid=?", c["id"]),
        "Снимок уже сохранён",
    )
    key = field(p, "number", 80)
    data = shared_conditions(db, c, key) if p.get("shared") is True else contract_mock(c, key)
    start = c["event_from"] or (day(p.get("date")) if p.get("date") else None)
    end = c["event_to"] or start
    if isinstance(data, dict) and not (
        start and data["start"] < start <= end < data["end"]
    ):
        data = "Уточните дату или границы покрытия"
    if isinstance(data, str):
        change(db, c, status="Уточнение")
        return {"note": data + " · повторите запрос, окончательного решения нет"}
    data.update(reason=field(p, "reason"), author=u["login"])
    db.execute(
        "INSERT INTO case_contracts VALUES(?,?,?,?,?)",
        (c["id"], key, data["version"], encode(data), now()),
    )
    change(db, c, event_from=start, event_to=end, status="Покрытие")
    return {"note": key + " · " + data["version"]}


@action("assign", "adjuster", "manager")
def assign(db, u, c, p):
    editable(db, c)
    check(
        row(db, "SELECT 1 FROM case_contracts WHERE cid=?", c["id"]), "Нужен снимок договора"
    )
    name = field(p, "expert")
    check(
        row(
            db,
            "SELECT 1 FROM users WHERE login=? AND dept=? AND active AND role='expert'",
            name,
            c["dept"],
        ),
        "Эксперт недоступен",
    )
    from .workplace import finish_visit
    finish_visit(db,c,u,"Переназначен",field(p,"reason"))
    change(db, c, expert=name, status="Осмотр")
    return {"note": name + " · " + field(p, "reason")}


@action("act", "expert")
def inspection(db, u, c, p):
    editable(db, c)
    lines = p.get("lines")
    check(isinstance(lines, list) and 1 <= len(lines) <= 100, "Требуются позиции")
    items = []
    for item in lines:
        check(isinstance(item, dict), "Неверная позиция")
        qty = number(item.get("qty"), 100000)
        check(qty > 0, "Нужно положительное количество")
        obj = field(item, "object")
        check(obj in ("Помещение", "Имущество"), "Объект вне поручения")
        items.append(
            {
                "name": field(item, "name"),
                "object": obj,
                "unit": field(item, "unit"),
                "qty": str(qty),
                "price": cents(item.get("price")),
            }
        )
    body = {
        "lines": items,
        "facts": field(p, "facts"),
        "statement": field(p, "statement"),
        "cause": field(p, "cause"),
        "visit": day(p.get("visit")),
    }
    act = db.execute(
        "INSERT INTO inspections(cid,stage,expert,at,body) VALUES(?,?,?,?,?)",
        (c["id"], c["stage"], u["login"], now(), encode(body)),
    ).lastrowid
    from .workplace import finish_visit
    finish_visit(db,c,u,"Завершён",None)
    change(db, c, expert=None, status="Акт получен")
    return {"note": f"Акт №{act}"}


def position_key(item):
    # The current product has two object codes. Monetary values are not identity.
    name = unicodedata.normalize("NFKC", item["name"]).casefold().replace("ё", "е")
    return item["object"], "".join(ch for ch in name if ch.isalnum())


def previous_positions(db, c):
    previous = {}
    for calc in db.execute(
        """SELECT x.id, x.act, x.body FROM calculations x JOIN decisions d ON d.calc=x.id
           JOIN cases s ON s.id=x.cid JOIN case_contracts p ON p.cid=x.cid
           WHERE s.event=? AND p.number=(SELECT number FROM case_contracts WHERE cid=?)
             AND (x.cid!=? OR x.stage<?) AND d.verdict='approved' ORDER BY x.id""",
        (c["event"], c["id"], c["id"], c["stage"]),
    ):
        for index, item in enumerate(json.loads(calc["body"]), 1):
            if item["included"]:
                previous[position_key(item)] = f"{calc['act']}/{index}"
    return previous


def check_supplement(db, c, items):
    used = previous_positions(db, c)
    review = row(db, "SELECT file FROM reviews WHERE cid=? AND stage=?", c["id"], c["stage"])
    for index, item in enumerate(items, 1):
        if not item["included"]:
            continue
        key = position_key(item)
        check(key[1], "Уточните наименование повреждения")
        check(key not in used,
              f"Позиция «{item['name']}» уже учтена (акт/строка {used.get(key)}). "
              "Исключите её из доплаты и укажите основание сравнения.")
        used[key] = item.get('source') or f'текущий/{index}'
        if c["stage"] == 1:
            continue
        check(review and item.get("review_file") == review["file"],
              "Требуется новый расчёт со сверкой доказательств")


@action("calculate", "adjuster")
def calculate(db, u, c, p):
    editable(db, c)
    act = latest(db, "inspections", c)
    check(act and not c["expert"], "Ожидается акт")
    items = json.loads(act["body"])["lines"]
    lines = p.get("lines")
    check(
        isinstance(lines, list)
        and len(lines) == len(items)
        and p.get("act") == act["id"],
        "Проверьте версию акта и позиции",
    )
    gross = 0
    for item, entry in zip(items, lines):
        check(
            isinstance(entry, dict) and isinstance(entry.get("included"), bool),
            "Нужно решение по каждой позиции",
        )
        price = cents(entry.get("price"))
        wear = number(entry.get("wear", 0), 1)
        amount = (
            rounded(number(item["qty"]) * price * (1 - wear))
            if entry["included"]
            else 0
        )
        item.update(
            included=entry["included"],
            reason=field(entry, "reason"),
            approved_price=price,
            wear=str(wear),
            amount=amount,
        )
        gross += amount
    if c["stage"] > 1:
        check(p.get("compared") is True, "Сопоставьте позиции с ранее признанным ущербом")
        review = row(db, "SELECT file FROM reviews WHERE cid=? AND stage=?", c["id"], c["stage"])
        check(review, "Нет основания пересмотра")
        for index, item in enumerate(items, 1):
            item["source"] = f"{act['id']}/{index}"
            item["review_file"] = review["file"]
    check_supplement(db, c, items)
    limits = exposure(db, c)
    fee, total = priced(gross, limits)
    old = latest(db, "calculations", c)
    delta = total - old["total"] if old else total
    idx = db.execute(
        """INSERT INTO calculations(cid,stage,act,author,at,body,gross,fee,total,delta)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (
            c["id"],
            c["stage"],
            act["id"],
            u["login"],
            now(),
            encode(items),
            gross,
            fee,
            total,
            delta,
        ),
    ).lastrowid
    db.execute("""INSERT INTO exposure(calc,number,prior_gross,committed,ceiling,remaining_fee)
                  VALUES(:calc,:number,:prior_gross,:committed,:ceiling,:remaining_fee)""",
               {"calc": idx, **limits})
    change(db, c, status="Согласование")
    return {"id": idx, "total": total, "note": f"Расчёт №{idx}"}


@action("return", "manager")
def send_back(db, u, c, p):
    calc = latest(db, "calculations", c)
    check(
        calc and not decision(db, calc) and c["status"] == "Согласование",
        "Нет расчёта для возврата",
    )
    reason = field(p, "reason")
    db.execute(
        "INSERT INTO decisions VALUES(?,?,?,?,?,?)",
        (calc["id"], u["login"], now(), "returned", reason, "М1"),
    )
    change(db, c, status="Доработка")
    return {"note": reason}


@reader
def evidence(db, u, c, out):
    cid = c["id"]
    out["files"] = rows(
        db,
        """SELECT f.*, coalesce(v.version,1) AS version, v.previous, v.reason,
             next.id AS successor, EXISTS(SELECT 1 FROM attachments_checked WHERE document=f.id) AS sealed
             FROM files f LEFT JOIN file_versions v ON v.id=f.id
             LEFT JOIN file_versions next ON next.previous=f.id WHERE f.cid=?"""
        + (" AND f.actor=? AND f.stage=?" if u["role"] == "expert" else "")
        + " ORDER BY f.id",
        *([cid, u["login"], c["stage"]] if u["role"] == "expert" else [cid]),
    )
    if u["role"] in ("expert", "intake"):
        return
    out["participants"] = rows(db, "SELECT * FROM participants WHERE cid=?", cid)
    out["amendments"] = rows(db, "SELECT * FROM amendments WHERE cid=?", cid)
    snap = row(db, "SELECT * FROM case_contracts WHERE cid=?", cid)
    out["policy"] = {**json.loads(snap["body"]), "at": snap["at"]} if snap else None
    out["event_history"] = rows(db, "SELECT * FROM event_history WHERE cid=? ORDER BY id", cid)
    if snap:
        out["exposure"] = exposure(db, c)
        used = previous_positions(db, c)
        out["prior_sources"] = [
            used.get(position_key(item))
            for item in json.loads((latest(db, "inspections", c) or {"body": "{}"})["body"]).get("lines", [])
        ]
    for key, table in [("acts", "inspections"), ("calcs", "calculations")]:
        out[key] = rows(db, f"SELECT * FROM {table} WHERE cid=? ORDER BY id", cid)
        for v in out[key]:
            v["body"] = json.loads(v["body"])
            if key == "calcs":
                limits = row(db, "SELECT * FROM exposure WHERE calc=?", v["id"])
                v["exposure"] = dict(limits) if limits else None
                if u["role"] in ("manager","control"):
                    proof=row(db,"SELECT body FROM route_history WHERE calc=?",v["id"])
                    v["route"]=json.loads(proof["body"]) if proof else None
                d = decision(db, v)
                v["decision"] = dict(d) if d else None
                v["documents"] = [
                    r[0]
                    for r in db.execute(
                        "SELECT document FROM attachments_checked WHERE calc=?",
                        (v["id"],),
                    )
                ]


@api_claims.post("/upload/{cid}")
def upload(cid: str, r: Request, files: list[UploadFile], previous: int | None = Form(None), reason: str = Form('')):
    check(1 <= len(files) <= 30, "Не более 30 файлов")
    result = []
    with tx(r) as db:
        u = user(db, r)
        c = getcase(db, u, cid)
        allow(u, "intake", "expert", "adjuster")
        if u["role"] == "adjuster":
            check(c["owner"] == u["login"], "Дело назначено другому сотруднику", 403)
        check(
            c["status"] != "Закрыто" or u["role"] == "intake",
            "Материал после закрытия принимает оператор",
        )
        if previous is not None:
            check(len(files) == 1, "Выберите один файл для новой версии")
            reason = field({"reason": reason}, "reason")
            prev = row(db, """SELECT f.*,coalesce(v.version,1) AS version FROM files f
                             LEFT JOIN file_versions v ON v.id=f.id WHERE f.id=? AND f.cid=?""", previous,cid)
            check(prev and (u["role"] != "expert" or prev["actor"] == u["login"] and prev["stage"] == c["stage"]),
                  "Недоступный документ",403)
            check(not row(db,"SELECT 1 FROM file_versions WHERE previous=?", previous),
                  "Версия устарела. Обновите список материалов",409)
            check(not row(db,"SELECT 1 FROM attachments_checked WHERE document=?", previous)
                  and c["status"] != "Закрыто" and prev["stage"] == c["stage"],
                  "Версия закреплена. Приложите отдельный материал для пересмотра",409)
        for f in files:
            name = Path(f.filename or "").name[:180]
            state = "Повреждён или формат не поддерживается"
            if not f.size or f.size > 80000000:
                state = "Пустой или больше 80 МБ"
            else:
                data = f.file.read()
                ext = Path(name).suffix.lower()
                valid = (
                    ext == ".pdf"
                    and data.startswith(b"%PDF-")
                    and b"%%EOF" in data[-1024:]
                ) or (
                    ext == ".png"
                    and data.startswith(b"\x89PNG")
                    and b"IEND" in data[-16:]
                )
                if ext == ".txt":
                    try:
                        valid = (
                            bool(data.decode("utf8").strip()) and b"\x00" not in data
                        )
                    except UnicodeError:
                        pass
                if valid:
                    sha = hashlib.sha256(data).hexdigest()
                    path = r.app.state.home / "files" / sha
                    if row(db, "SELECT 1 FROM files WHERE cid=? AND sha=?", cid, sha):
                        state = "Повтор"
                    else:
                        if not path.exists():
                            from tempfile import NamedTemporaryFile
                            with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                                tmp.write(data)
                            Path(tmp.name).replace(path)
                        else:
                            verify_material(r.app.state.home, {"sha":sha, "id":name})
                        fid = db.execute(
                            "INSERT INTO files(cid,name,sha,kind,actor,at,stage) VALUES(?,?,?,?,?,?,?)",
                            (cid, name, sha, ext, u["login"], now(), c["stage"]),
                        ).lastrowid
                        if previous is not None:
                            db.execute("INSERT INTO file_versions VALUES(?,?,?,?)",
                                       (fid, previous, prev["version"] + 1, reason))
                            audit(db,u["login"],cid,"Новая версия документа",f"№{previous} → №{fid} · {reason}")
                        state = "Принят"
            result.append({"name": name, "result": state})
        audit(db, u["login"], cid, "Материалы", encode(result))
        change(db, c, rev=c["rev"] + 1)
    return result


@api_claims.get("/files/{fid}")
def download(fid: int, r: Request):
    with tx(r) as db:
        u = user(db, r)
        f = row(db, "SELECT * FROM files WHERE id=?", fid)
        check(f, "Нет доступа", 403)
        c = getcase(db, u, f["cid"])
        check(
            u["role"] != "expert"
            or f["actor"] == u["login"]
            and f["stage"] == c["stage"],
            "Нет доступа",
            403,
        )
        path = r.app.state.home / "files" / f["sha"]
        verify_material(r.app.state.home, f)
        audit(db, u["login"], f["cid"], "Выдача файла", str(fid))
        return FileResponse(
            path, filename=f["name"], media_type="application/octet-stream"
        )


@action("participant", "adjuster")
def participant(db, u, c, p):
    role = field(p, "role")
    check(
        role
        in (
            "Выгодоприобретатель",
            "Страхователь",
            "Собственник",
            "Заявитель",
            "Представитель",
            "Получатель",
        ),
        "Неизвестная роль",
    )
    start = day(p.get("since"))
    end = day(p["until"]) if p.get("until") else None
    check(
        (role != "Представитель" or end) and (not end or start <= end),
        "Проверьте срок полномочий",
    )
    db.execute(
        "INSERT INTO participants(cid,person,role,basis,since,until_date) VALUES(?,?,?,?,?,?)",
        (c["id"], field(p, "person"), role, field(p, "basis"), start, end),
    )
    return {"note": role}


@action("amend", "adjuster", closed=True)
def amend(db, u, c, p):
    file = field(p, "file")
    check(
        row(db, "SELECT 1 FROM files WHERE id=? AND cid=?", file, c["id"]),
        "Нужен материал дела",
    )
    check(
        row(db, "SELECT 1 FROM case_contracts WHERE cid=?", c["id"]), "Сначала нужен договор"
    )
    db.execute(
        "INSERT INTO amendments(cid,file,object,impact,actor,at) VALUES(?,?,?,?,?,?)",
        (c["id"], file, field(p, "object"), field(p, "impact"), u["login"], now()),
    )
    return {"note": "Новое условие. Руководителю требуется проверить влияние на расчёт"}


@action("amend_decision", "manager", closed=True)
def amendment_decision(db, u, c, p):
    check(type(p.get("id")) is int, "Неверный номер")
    check(
        db.execute(
            "UPDATE amendments SET result=?,resolved_by=? WHERE id=? AND cid=? AND result IS NULL",
            (field(p, "reason"), u["login"], p["id"], c["id"]),
        ).rowcount,
        "Нет открытого вопроса",
    )
    return {"note": field(p, "reason")}


def verify_material(home, f):
    try:
        with (home / "files" / f["sha"]).open("rb") as data:
            ok = hashlib.file_digest(data, "sha256").hexdigest() == f["sha"]
    except OSError:
        ok = False
    check(ok, f"Недоступен материал №{f['id']}. Операция приостановлена", 503)


def verified_files(db, c, home, calc):
    """The demo requires all evidence on file at approval to be readable."""
    documents = rows(db, """SELECT * FROM files f WHERE cid=?
                     AND NOT EXISTS(SELECT 1 FROM file_versions v WHERE v.previous=f.id) ORDER BY id""", c["id"])
    check(documents, "Приложите подтверждающие материалы до утверждения")
    for f in documents:
        verify_material(home, f)
        db.execute("INSERT INTO attachments_checked VALUES(?,?)", (calc, f["id"]))
