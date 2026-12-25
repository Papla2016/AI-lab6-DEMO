"""Populate and verify Appendix A in a *new* directory through the application API."""

import hashlib
import json
import os
import argparse
from datetime import datetime, UTC
from uuid import uuid4
from pathlib import Path

from fastapi.testclient import TestClient

from checks.calendar17 import TestCalendar, april
from opora.app import create

# Figures are input data from §8.2. The two split schedules are test assumptions.
SCHEDULES = {
    "CL17001": (260000, 15000, [100000, 145000]),
    "CL17002": (180000, 10000, [106250, 63750]),
    "CL17003": (80000, 0, [80000]),
    "CL17004": (420000, 25000, [395000]),
}


def populate(home):
    home.mkdir(mode=0o700)
    manifest = {"version": "А.17/2", "cases": {}}
    with april(), TestClient(create(home)) as client:

        def login(login):
            r = client.post(
                "/api/login",
                json={
                    "login": login,
                    "password": os.getenv("OPORA_PASSWORD", "demo17"),
                },
            )
            r.raise_for_status()
            client.headers["X-CSRF"] = r.json()["csrf"]

        for cid, (loss, deductible, schedule) in SCHEDULES.items():
            url = "/api/cases/" + cid

            def snapshot(url=url):
                r = client.get(url)
                r.raise_for_status()
                return r.json()

            def run(op, url=url, **params):
                r = client.post(
                    url + "/" + op, json=dict(rev=snapshot()["rev"], **params)
                )
                r.raise_for_status()
                return r.json()

            login("adjuster")
            sample = snapshot()
            assert (sample["sample"], sample["deductible"]) == (
                loss * 100,
                deductible * 100,
            )
            run("policy", number="P-" + cid, reason="Учебный залив по приложению А")
            run("assign", expert="expert", reason="Осмотр " + sample["property"])
            login("expert")
            data = f"{cid} · Учебный акт осмотра · {loss}".encode()
            r = client.post("/api/upload/" + cid, files={"files": (cid + ".txt", data)})
            assert r.json()[0]["result"] == "Принят"
            run(
                "act",
                facts="Следы протечки",
                statement="Протечка",
                cause="Вода",
                visit="2027-03-16",
                lines=[
                    {
                        "name": "Отделка",
                        "unit": "шт",
                        "qty": 1,
                        "price": loss,
                        "object": "Помещение",
                    }
                ],
            )
            login("adjuster")
            calc = run(
                "calculate",
                act=snapshot()["acts"][0]["id"],
                lines=[
                    {"price": loss, "included": True, "reason": "Включена в покрытие"}
                ],
            )
            assert calc["total"] == sum(schedule) * 100
            shares = ["0.625", "0.375"] if cid == "CL17002" else ["1"]
            roles = [
                "Страхователь",
                "Собственник",
                "Заявитель",
                "Представитель",
                "Выгодоприобретатель",
                "Получатель",
            ]
            for role in roles:
                run(
                    "participant",
                    role=role,
                    person=f"{role} {cid}",
                    basis="Соглашение А.17",
                    since="2027-01-01",
                    until="2035-12-31",
                )
            login("manager")
            run("approve", reason="Контрольный пример")
            snap = snapshot()
            assert {p["role"] for p in snap["participants"]} == set(roles)
            parts = []
            for participant, share in zip(snap["participants"][-len(shares) :], shares):
                right = run(
                    "grant_right",
                    participant=str(participant["id"]),
                    file=str(snap["files"][0]["id"]),
                    share=share,
                    reason="Соглашение А.17",
                )
                parts.append(
                    dict(
                        recipient=participant["person"], right=right["id"], share=share
                    )
                )
            login("finance")
            run("allocate", parts=parts)
            invoices = []
            allocations = snapshot()["allocations"]
            for i, amount in enumerate(schedule):
                oid = run(
                    "order",
                    intent=f"{cid}-tranche-{i}",
                    amount=amount,
                    account="TEST-" + str(i),
                    allocation=str(allocations[i % len(shares)]["id"]),
                )["id"]
                invoices.append((oid, amount))
            login("checker")
            for oid, _ in invoices:
                run("verify", id=oid)
            login("finance")
            for oid, amount in invoices:
                if cid == "CL17004":
                    TestCalendar.month = 4
                run("send", id=oid)
                run(
                    "bank",
                    id=oid,
                    amount=amount,
                    reference=f"{cid}-{oid}",
                    version="1",
                    currency="RUB",
                    result="Проведено",
                    effective="2027-03-30" if cid == "CL17004" else "2027-03-19",
                )
            if cid == "CL17004":
                a, b = [
                    run("report", mode=mode, cutoff="2027-03-31")
                    for mode in ("Известно тогда", "Пересчитано")
                ]
                assert (
                    a["totals"]["Оплачено"] == 0 and b["totals"]["Оплачено"] == 39500000
                )
            login("adjuster")
            run("close", reason="Учебный пример, перечисления подтверждены")
            login("control")
            record = snapshot()
            assert record["balances"][0]["value"] == 0
            assert record["files"][0]["sha"] == hashlib.sha256(data).hexdigest()
            old = record["calcs"][0]
            limits = old["exposure"]
            gross = sum(line["amount"] for line in old["body"])
            fee = min(gross, limits["remaining_fee"])
            total = min(gross - fee, max(0, limits["ceiling"] - limits["committed"]))
            assert (gross, fee, total) == (loss * 100, deductible * 100, calc["total"])
            assert old["documents"] == [record["files"][0]["id"]]
            assert old["act"] == record["acts"][0]["id"]
            paid = -sum(
                line["amount"] for line in record["ledger"] if line["kind"] == "Оплата"
            )
            assert paid == total and [o["amount"] for o in record["orders"]] == [
                s * 100 for s in schedule
            ]
            assert all(o["state"] == "Проведено" for o in record["orders"])
            manifest["cases"][cid] = {
                "property": record["property"],
                "paid": paid,
                "formula": {
                    "version": "RUB-1",
                    "gross": gross,
                    "fee": fee,
                    "total": total,
                    "inputs": limits,
                },
                "schedule": schedule,
                "participants": record["participants"],
                "files": record["files"],
                "balances": record["balances"],
                "calc": calc["id"],
                "orders": [x[0] for x in invoices],
            }
        client.post("/api/logout").raise_for_status()
    (home / "package.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2)
    )
    print("Проверено", list(manifest["cases"]), home)


def reset(series):
    """Atomic switch for an offline, dedicated series on a POSIX host."""
    from fcntl import LOCK_EX, LOCK_NB, flock

    marker = series / ".opora-package"
    current = series / "current"
    if not series.exists():
        series.mkdir(mode=0o700)
        marker.write_text("A17")
    if (
        series.is_symlink()
        or marker.is_symlink()
        or not marker.is_file()
        or marker.read_text() != "A17"
    ):
        raise ValueError("Укажите отдельный каталог для серии пакетов")
    with marker.open("rb") as lock:
        flock(lock, LOCK_EX | LOCK_NB)
        previous = None
        if current.is_symlink():
            previous = os.readlink(current)
            if (
                Path(previous).name != previous
                or not previous.startswith("run-")
                or not (current / "reset.json").is_file()
            ):
                raise ValueError("Нарушена ссылка на текущий пакет")
        elif current.exists():
            raise ValueError("Занят путь current")
        batch = series / ("run-" + uuid4().hex)
        populate(batch)
        log = {
            "at": datetime.now(UTC).isoformat(),
            "previous": previous,
            "batch": batch.name,
            "sha256": hashlib.sha256((batch / "package.json").read_bytes()).hexdigest(),
        }
        (batch / "reset.json").write_text(json.dumps(log, indent=2))
        link = series / ("." + batch.name)
        link.symlink_to(batch.name, target_is_directory=True)
        link.replace(current)
        return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    (reset if args.reset else populate)(args.directory)
