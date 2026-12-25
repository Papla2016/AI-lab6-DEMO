"""Transactional outbox to the isolated banking simulator. Local polling only."""
import asyncio
import json
import logging
import sqlite3
import time
from contextlib import asynccontextmanager

import httpx
from fastapi import HTTPException

from . import finance
from .claims import verify_material
from .core import audit, check, connect, now, row, rows

LOG = logging.getLogger(__name__)
SCENARIOS = ("paid", "delayed", "declined", "duplicate", "returned")
ACTIVE = ("В очереди", "Принято банком", "Повтор")


def enqueue(db, c, p):
    scenario = p.get("scenario", "paid")
    check(scenario in SCENARIOS, "Неизвестный сценарий банка")
    job = row(db, "SELECT scenario FROM bank_queue WHERE oid=?", p["id"])
    if job:
        check(job["scenario"] == scenario, "Нельзя менять сценарий принятой команды", 409)
        return
    check(row(db, "SELECT count(*) FROM bank_queue WHERE state!='Завершено'")[0] < 1000,
          "Очередь банка переполнена, повторите позднее", 503)
    db.execute("INSERT INTO bank_queue(oid,scenario,state,created) VALUES(?,?,?,?)",
               (p["id"], scenario, ACTIVE[0], now()))


def preflight(db, home, order):
    """Check current business state after the bank confirms absence of the key."""
    c = row(db, "SELECT * FROM cases WHERE id=?", order["cid"])
    check(order["state"] == "Отправлено" and order["verifier"]
          and order["verifier"] != order["creator"], "Проверьте статус и реквизиты")
    check(not row(db, "SELECT 1 FROM amendments WHERE cid=? AND result IS NULL", c["id"]),
          "Новые условия требуют проверки")
    if order["allocation"]:
        right = finance.check_allocation(db, c, order["allocation"], order["recipient"])
        evidence = row(db, "SELECT id,sha FROM files WHERE id=? AND cid=?", right["file"], c["id"])
        check(evidence, "Нет подтверждения права")
        verify_material(home, evidence)


def record_attempt(db, oid, result):
    db.execute("INSERT INTO bank_attempts(oid,at,result) VALUES(?,?,?)", (oid, now(), result))


def matches_history(db,job,status):
    events = status.get("events")
    if not isinstance(events,list) or len(events)<job["processed"]:
        return False
    if job["state"]=="Завершено" and (not status["complete"] or job["processed"]!=len(events)):
        return False
    for event in events[:job["processed"]]:
        if not isinstance(event,dict):
            return False
        msg=row(db,"SELECT * FROM messages WHERE oid=? AND reference=?",job["oid"],event.get("reference"))
        if not msg:
            return False
        stored=json.loads(msg["payload"])
        if (stored[4],stored[5]) != (event.get("result"),event.get("effective")):
            return False
    return True


def apply_events(db, oid, status):
    job = row(db, "SELECT * FROM bank_queue WHERE oid=?", oid)
    check(matches_history(db,job,status),"Изменился журнал результатов банка")
    if job["state"] not in ACTIVE:
        return
    c = row(db, "SELECT c.* FROM cases c JOIN orders o ON o.cid=c.id WHERE o.id=?", oid)
    actor = {"login": "bank-mock", "role": "finance", "dept": c["dept"]}
    order = status["order"]
    processed = job["processed"]
    events = status["events"]
    check(isinstance(events, list) and (events or not status["complete"]), "Неполный ответ банка")
    state = "Завершено" if status["complete"] else "Принято банком"
    for event in events[processed:]:
        amount = order["amount"]
        result = finance.bank(db, actor, c, {
            "id": oid, "amount": f"{amount // 100}.{amount % 100:02d}", "currency": order["currency"],
            "version": str(order["version"]), "reference": event["reference"], "result": event["result"],
            "reason": "Тестовый отказ банка", "effective": event["effective"],
        })
        processed += 1
        audit(db, actor["login"], c["id"], "Результат банка MOCK", result["note"])
        if not result.get("duplicate"):
            db.execute("UPDATE cases SET rev=rev+1 WHERE id=?", (c["id"],))
        if result.get("conflict"):
            state = "Разбор"
            break
    db.execute("""UPDATE bank_queue SET state=?,accepted=1,processed=?,error=NULL,
                  retry_at=unixepoch()+1 WHERE oid=?""", (state, processed, oid))
    record_attempt(db, oid, state)


def exchange_one(home, client, oid):
    with connect(home) as db:
        job = row(db, "SELECT * FROM bank_queue WHERE oid=?", oid)
        if job["state"] not in ACTIVE:
            return
        order = row(db, "SELECT * FROM orders WHERE id=?", oid)
        packet = {"id": oid, "key": order["op"], "account": order["account"],
                  "amount": order["amount"], "version": order["version"],
                  "currency": "RUB", "scenario": job["scenario"]}
        db.execute("""UPDATE bank_queue SET attempts=attempts+1,last_attempt=?,
                      retry_at=unixepoch()+10 WHERE oid=?""", (now(), oid))
    # No SQLite lock is held during either network round trip.
    response = client.post("/v1/status", json={"key": packet["key"]})
    if response.status_code == 404:
        check(not job["accepted"], "Банк не нашёл ранее принятый ключ")
        with connect(home, False) as db:
            preflight(db, home, row(db, "SELECT * FROM orders WHERE id=?", oid))
        response = client.post("/v1/orders", json=packet)
        check(response.status_code not in (409, 422), "Банк отклонил параметры операции")
        response.raise_for_status()
        check(response.status_code == 202 and response.json().get("mode") == "MOCK"
              and response.json().get("accepted") is True, "Неизвестный ответ приёма")
        with connect(home) as db:
            db.execute("""UPDATE bank_queue SET state='Принято банком',accepted=1,error=NULL,
                         retry_at=unixepoch()+1 WHERE oid=? AND accepted=0""", (oid,))
            record_attempt(db, oid, "Принято банком")
        return
    response.raise_for_status()
    status = response.json()
    check(status["mode"] == "MOCK" and status["order"] == packet, "Данные банка расходятся с распоряжением")
    with connect(home) as db:
        apply_events(db, oid, status)


def poll(home, client, *, scheduled=False):
    if (home / "exchange.paused").exists():
        return
    with connect(home, False) as db:
        jobs = rows(db, """SELECT * FROM bank_queue WHERE state IN (?,?,?)
              AND retry_at<=? ORDER BY retry_at,oid LIMIT 25""", *ACTIVE,
                    int(time.time()) if scheduled else 2**62)
    for job in jobs:
        oid = job["oid"]
        try:
            exchange_one(home, client, oid)
        except (httpx.HTTPError, HTTPException, KeyError, TypeError, ValueError) as exc:
            retry = isinstance(exc, httpx.HTTPError)
            state = "Повтор" if retry else "Разбор"
            issue = "Канал MOCK недоступен" if retry else "Проверка распоряжения или ответа не пройдена"
            with connect(home) as db:
                db.execute("UPDATE bank_queue SET state=?,error=?,retry_at=unixepoch()+? WHERE oid=?",
                           (state, issue, min(60, 2 ** min(job["attempts"], 6)), oid))
                record_attempt(db, oid, issue)
                if not retry:
                    c = row(db, "SELECT c.* FROM cases c JOIN orders o ON c.id=o.cid WHERE o.id=?", oid)
                    finance.dispute(db, c, oid, issue)
                    audit(db, "bank-mock", c["id"], "Сверка", issue, "Разбор")
                    db.execute("UPDATE cases SET rev=rev+1 WHERE id=?", (c["id"],))


@asynccontextmanager
async def worker(home, url):
    if not url:
        yield
        return
    if url not in ("http://bank:8090", "http://127.0.0.1:8090"):
        raise ValueError("Разрешён только локальный эмулятор банка")
    stop = asyncio.Event()

    async def consume():
        with httpx.Client(base_url=url, trust_env=False, timeout=3) as client:
            while not stop.is_set():
                try:
                    await asyncio.to_thread(poll, home, client, scheduled=True)
                except sqlite3.Error:
                    LOG.exception("Ошибка очереди MOCK")
                try:
                    await asyncio.wait_for(stop.wait(), 0.6)
                except TimeoutError:
                    pass

    task = asyncio.create_task(consume())
    try:
        yield
    finally:
        stop.set()
        await task


def reconcile(home, client, *, resume=False):
    """Offline restore only. Read the independent journal, never submit orders."""
    marker = home / "exchange.paused"
    if not marker.is_file():
        raise ValueError("Сверка разрешена только в приостановленной копии")
    with connect(home, False) as db:
        ops = {x["op"]: x for x in rows(db, """SELECT o.id,o.op,o.account,o.version,o.amount,q.scenario
                FROM orders o JOIN bank_queue q ON q.oid=o.id""")}
    inventory = client.get("/v1/inventory").raise_for_status().json()
    check(inventory["mode"] == "MOCK", "Неверный контур")
    bank_keys = set(inventory["keys"])
    unknown = len(bank_keys.symmetric_difference(ops))
    statuses = {}
    for key in bank_keys.intersection(ops):
        local = ops[key]
        status = client.post("/v1/status", json={"key": key}).raise_for_status().json()
        expected = {"key": key, "currency": "RUB",
                    **{k: local[k] for k in ("id", "amount", "scenario", "account", "version")}}
        if status["mode"] != "MOCK" or status["order"] != expected:
            unknown += 1
        else:
            statuses[local["id"]] = status
    with connect(home) as db:
        for oid, status in statuses.items():
            job=row(db,"SELECT * FROM bank_queue WHERE oid=?",oid)
            if not matches_history(db,job,status):
                unknown+=1
                continue
            apply_events(db, oid, status)
        unresolved = row(db, "SELECT count(*) FROM bank_queue WHERE state='Разбор'")[0]
        confirmed = row(db, "SELECT count(*) FROM orders o JOIN bank_queue q ON q.oid=o.id "
                            "WHERE o.state='Проведено'")[0]
        resume = bool(resume and not unknown and not unresolved)
        result = {"unknown": unknown, "unresolved": unresolved, "confirmed": confirmed, "resumed": resume}
        audit(db, "bank-mock", None, "Сверка восстановления", str(result))
    if resume:
        marker.unlink()
    return result
