import sqlite3
import tempfile
import unittest
from uuid import uuid4
from pathlib import Path

from fastapi.testclient import TestClient

from opora.app import create


class Workflow(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.app = create(self.home)
        self.client = TestClient(self.app).__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)
        self.cid = "CL17001"

    def login(self, name):
        res = self.client.post("/api/login", json={"login": name, "password": "demo17"})
        self.assertEqual(res.status_code, 200, res.text)
        self.client.headers["X-CSRF"] = res.json()["csrf"]

    def detail(self):
        res = self.client.get("/api/cases/" + self.cid)
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()

    def do(self, op, expected=200, **data):
        data.setdefault("rev", self.detail()["rev"])
        res = self.client.post("/api/cases/" + self.cid + "/" + op, json=data)
        self.assertEqual(res.status_code, expected, res.text)
        return res.json()

    def test_access(self):
        self.assertEqual(self.client.get("/api/cases").status_code, 401)
        for name in ["expert", "north", "admin"]:
            self.login(name)
            self.assertEqual(self.client.get("/api/cases").json(), [])
            self.assertEqual(self.client.get("/api/cases/" + self.cid).status_code, 403)
        self.login("finance")
        self.assertEqual(self.client.post("/api/users/control").status_code, 403)
        self.login("admin")
        with sqlite3.connect(self.home / "base.db") as db:
            db.execute(
                "INSERT INTO sessions VALUES('parallel','finance','x',unixepoch()+5000)"
            )
        self.assertEqual(self.client.post("/api/users/finance").status_code, 200)
        with sqlite3.connect(self.home / "base.db") as db:
            self.assertEqual(
                db.execute(
                    "SELECT COUNT(*) FROM sessions WHERE login='finance'"
                ).fetchone()[0],
                0,
            )
        self.client.headers.pop("X-CSRF")
        self.assertEqual(self.client.post("/api/users/control").status_code, 403)

    def test_restart(self):
        self.login("manager")
        self.assertEqual(self.detail()["sample"], 26000000)
        with sqlite3.connect(self.home / "base.db") as db:
            db.execute("INSERT INTO cases(id,dept) VALUES('OTHER','Север')")
        with TestClient(create(self.home)) as client:
            client.cookies.update(self.client.cookies)
            self.assertEqual(len(client.get("/api/cases").json()), 4)
        with sqlite3.connect(self.home / "base.db") as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM cases").fetchone()[0], 5)

    def act(self, amount=260000, supplemental=False, materials=True):
        self.login(getattr(self, "owner", "adjuster"))
        if not self.detail()["policy"]:
            self.do(
                "policy",
                number="P-" + self.cid,
                reason="Залив подтверждён",
                date="2027-03-14",
            )
        if materials and not self.detail()["files"]:
            res = self.client.post("/api/upload/" + self.cid, files={"files": ("rights.txt", b"proof")})
            self.assertEqual(res.json()[0]["result"], "Принят")
        self.do("assign", expert="expert", reason="Осмотр")
        self.login("expert")
        self.assertNotIn("contact", self.detail())
        self.assertNotIn("policy", self.detail())
        lines = [
            {"name": n, "object": obj, "price": v, "qty": 1, "unit": "шт"}
            for n, obj, v in [
                ("Потолок", "Помещение", amount - 1000),
                ("Шкаф", "Имущество", 1000),
                ("Обогреватель", "Имущество", 500),
            ]
        ]
        if supplemental:
            # Distinct additional damage. The old positions are replayed in test_safeguards.
            lines[0]["name"], lines[1]["name"] = "Перекрытие", "Тумба"
        self.do(
            "act",
            lines=lines,
            facts="Следы",
            statement="Залив",
            cause="Вода",
            visit="2027-03-16",
        )
        self.assertEqual(self.client.get("/api/cases/" + self.cid).status_code, 403)
        self.login(getattr(self, "owner", "adjuster"))
        self.lines = [
            {
                "included": i < 2,
                "price": v["price"],
                "reason": "покрыт" if i < 2 else "исключение",
            }
            for i, v in enumerate(lines)
        ]
        self.act_id = self.detail()["acts"][-1]["id"]

    def calc(self):
        return self.do("calculate", act=self.act_id, lines=self.lines, compared=True)

    def test_intake(self):
        self.login("intake")
        data = {
            "external": "7",
            "description": "Залив дома",
            "contact": "a@example.invalid",
            "received": "2027-03-15",
        }

        def submit():
            return self.client.post("/api/cases", json=data)

        self.cid = submit().json()["id"]
        data.update(description="Залив  дома")
        self.assertTrue(submit().json()["duplicate"])
        data.update(description="Другое")
        self.assertEqual(submit().status_code, 409)
        self.assertIsNone(self.detail()["event_from"])
        self.login(getattr(self, "owner", "adjuster"))
        self.do("policy", number="OFFLINE")
        self.assertIsNone(self.detail()["policy"])
        self.act()
        self.assertEqual(self.calc()["total"], 24500000)

    def test_revision(self):
        self.act()
        self.lines[0]["price"] -= 10000
        self.assertEqual(self.calc()["total"], 23500000)
        self.login("manager")
        self.do("return", reason="Уточнить отделку")
        self.login(getattr(self, "owner", "adjuster"))
        self.lines[0]["price"] += 10000
        self.assertEqual(self.calc()["total"], 24500000)
        a, b = self.detail()["calcs"]
        self.assertEqual(a["decision"]["comment"], "Уточнить отделку")
        self.assertEqual(b["delta"], 1000000)
        self.assertEqual(b["body"][2]["amount"], 0)

    def test_files(self):
        self.login("intake")

        def upload(nums):
            return self.client.post(
                "/api/upload/" + self.cid,
                files=[("files", ("act.txt", v)) for v in nums],
            ).json()

        upload([b"a", b"b"])
        results = upload([b"a", b"b", b"\xff"] + [str(i).encode() for i in range(7)])
        self.assertEqual([x["result"] for x in results].count("Принят"), 7)
        self.assertEqual(len(self.detail()["files"]), 9)

    def authorize(self, parts):
        self.login(getattr(self, "owner", "adjuster"))
        for part in parts:
            self.do("participant", person=part["recipient"], role="Получатель",
                    basis=part["basis"], since="2025-01-01", until="2035-01-01")
            part["participant"] = str(self.detail()["participants"][-1]["id"])
        self.login("manager")
        for part in parts:
            part["right"] = self.do("grant_right", participant=part.pop("participant"),
                                    file=str(self.detail()["files"][0]["id"]),
                                    share=part["share"], reason="Проверено")["id"]
        self.login("finance")

    def approved(self, amount=260000, share="1", supplemental=False):
        self.act(amount, supplemental)
        self.calc()
        self.do("approve", 403, reason="Сам")
        self.login("manager")
        self.do("approve", reason="Согласовано")
        self.login("finance")
        parts = [{"share": share, "recipient": "А", "basis": "Собственник"}]
        if share != "1":
            parts.append({"share": "0.5", "recipient": "Б", "basis": "Подрядчик"})
        self.authorize(parts)
        self.do("allocate", parts=parts)
        self.aid = str(self.detail()["allocations"][0]["id"])

    def issue(self, amount, aid=None):
        return self.do(
            "order", intent=str(uuid4()), allocation=aid or self.aid, amount=amount, account="TEST-A"
        )["id"]

    def send(self, oid):
        self.login("checker")
        self.do("verify", id=oid)
        self.login("finance")
        return self.do("send", id=oid)["key"]

    def pay(self, oid, amount, result="Проведено", version="1", **options):
        p = {
            "id": oid,
            "amount": amount,
            "result": result,
            "reference": "B" + str(oid),
            "currency": "RUB",
            "version": version,
            "effective": "2027-03-19",
            "reason": "Счёт закрыт",
        }
        p.update(options)
        return self.do("bank", **p)

    def test_split(self):
        self.approved()
        x = self.issue(70000)
        self.do("verify", 403, id=x)
        self.assertEqual(self.send(x), self.do("send", id=x)["key"])
        self.pay(x, 70000)
        self.assertTrue(self.pay(x, 70000)["duplicate"])
        y = self.issue(175000)
        self.send(y)
        self.pay(y, 175000)
        self.assertEqual(len(self.detail()["ledger"]), 3)
        self.login(getattr(self, "owner", "adjuster"))
        self.do("close", reason="Завершено")
        self.assertEqual(self.detail()["closings"][0]["paid"], 24500000)
        self.do("reserve", 422, component="Юрист", amount=100, reason="Правка")

    def test_reserve(self):
        self.approved()
        self.do("reserve", amount=180000, component="Возмещение", reason="Пересмотр")
        x = self.issue(70000)
        y = self.issue(20000)
        self.send(x)
        self.send(y)
        self.pay(x, 70000)
        self.pay(y, 20000, "Отказ")
        self.pay(x, 70000)
        self.do(
            "transfer",
            422,
            source="Возмещение",
            target="Юрист",
            amount=110001,
            reason="Тест",
        )
        self.assertEqual(self.detail()["balances"][0]["value"], 11000000)
        self.assertEqual(len(self.detail()["ledger"]), 3)
        self.assertTrue(self.pay(x, 71000)["conflict"])
        self.assertTrue(self.detail()["tasks"])

    def test_replacement(self):
        self.approved(260000, "0.5")
        x = self.issue(122500)
        y = self.issue(122500, str(self.detail()["allocations"][1]["id"]))
        self.send(x)
        self.send(y)
        self.pay(x, 122500)
        self.pay(y, 122500, "Отказ")
        z = self.do("replace", id=y, account="TEST-B", reason="Новый счёт")["id"]
        self.do("send", 422, id=z)
        self.do("verify", 403, id=z)
        self.send(z)
        self.pay(z, 122500, version="2")
        self.pay(x, 122500)
        self.assertEqual(
            [o["state"] for o in self.detail()["orders"]],
            ["Проведено", "Заменено", "Проведено"],
        )
        self.assertEqual(self.detail()["balances"][0]["value"], 0)

    def test_change_before_send(self):
        self.approved(260000, "0.5")
        x = self.issue(122500)
        y = self.issue(122500, str(self.detail()["allocations"][1]["id"]))
        self.login("checker")
        for oid in (x, y):
            self.do("verify", id=oid)
        self.login("finance")
        z = self.do("replace", id=y, account="TEST-2", reason="Смена")["id"]
        self.do("send", 422, id=y)
        self.do("send", 422, id=z)
        self.do("send", id=x)
        self.send(z)
        self.assertTrue(self.pay(z, 122500, version="2", currency="USD")["conflict"])
        self.assertEqual(self.detail()["balances"][0]["value"], 24500000)

    def test_bill_reopen(self):
        self.cid = "CL17003"
        self.approved(80000)
        oid = self.issue(80000)
        self.send(oid)
        self.pay(oid, 80000)
        self.do("bill", other="CL17002", amount="12000", ref="INV1")
        self.login("adjuster")
        self.do("close", 422, reason="Рано")
        self.login("manager")
        oid = self.do("split_bill", id=1, first=7000, rule="По часам")["id"]
        self.send(oid)
        self.pay(oid, 12000)
        self.assertEqual(self.detail()["ledger"][-1]["amount"], -700000)
        self.cid = "CL17002"
        self.assertEqual(self.detail()["ledger"][-1]["amount"], -500000)
        self.cid = "CL17003"
        self.login("adjuster")
        self.do("close", reason="Выполнено")
        self.do("letter", address="client3@example.invalid", confirm=True)
        self.login("intake")
        self.client.post(
            "/api/upload/" + self.cid, files={"files": ("скрытое.txt", b"evidence")}
        )
        self.login("manager")
        params = {
            "reason": "Скрытый ущерб",
            "file": str(self.detail()["files"][-1]["id"]),
            "representative": "rep@example.invalid",
            "expires": "2035-01-01",
        }
        self.do("reopen", 422, reviewer="adjuster", **params)
        self.do("reopen", reviewer="reviewer", **params)
        self.owner = "reviewer"
        self.approved(9000, supplemental=True)
        self.assertEqual(self.detail()["calcs"][-1]["total"], 900000)
        self.assertEqual(len(self.detail()["orders"]), 2)
        oid = self.issue(9000)
        self.send(oid)
        self.pay(oid, 9000)
        self.assertEqual(self.detail()["balances"][0]["value"], 0)

    def test_receipt_report(self):
        from checks.calendar17 import TestCalendar, april

        clock = april()
        clock.start()
        self.addCleanup(clock.stop)
        self.approved()
        x = self.issue(70000)
        self.send(x)
        TestCalendar.month = 4
        self.pay(x, 70000, effective="2027-03-30")
        self.login("lawyer")
        self.do("recovery", id=x, debtor="Тест", basis="Акт", amount=50000)
        self.do("recovery", 422, id=x, debtor="Тест", basis="Повтор", amount=50000)
        self.login("finance")
        self.do("receipt", ref="R-1", amount=9000, effective="2027-03-31")
        self.do("apply_receipt", id=1, recovery="1")
        old, new = [
            self.do("report", cutoff="2027-03-31", mode=m)
            for m in ["Известно тогда", "Пересчитано"]
        ]
        self.assertEqual(old["totals"]["Поступило"], 0)
        self.assertEqual(new["totals"]["Распределено"], 900000)
        self.assertEqual(new["totals"]["Оплачено"], 7000000)
        self.assertTrue(new["late"])
        self.assertEqual(self.detail()["reports"][0]["body"], old)

    def test_snapshot(self):
        import io
        import json
        import zipfile

        from opora.archive import backup, restore

        self.login("intake")
        self.client.post(
            "/api/upload/" + self.cid, files={"files": ("act.txt", b"evidence")}
        )
        self.approved()
        x = self.issue(70000)
        self.send(x)
        self.pay(x, 70000)
        y = self.issue(50000)
        self.send(y)
        self.login("control")
        archive = self.client.get("/api/archive/" + self.cid)
        with zipfile.ZipFile(io.BytesIO(archive.content)) as z:
            m = json.loads(z.read("manifest.json"))
            self.assertNotIn("account", m["orders"][0])
            self.assertEqual(z.read("files/" + m["files"][0]["sha"]), b"evidence")
        with tempfile.TemporaryDirectory() as d:
            src, dst = Path(d) / "snapshot", Path(d) / "restored"
            backup(self.home, src)
            self.assertEqual(restore(src, dst)["pending"], [y])
            with TestClient(create(dst)) as app:
                app.cookies.update(self.client.cookies)
                self.assertEqual(app.get("/api/me").status_code, 401)
                app.post("/api/login", json={"login": "manager", "password": "demo17"})
                copy = app.get("/api/cases/" + self.cid).json()
                for key in ["ledger", "calcs", "orders", "files", "balances"]:
                    self.assertEqual(copy[key], m[key])
            (src / "files" / m["files"][0]["sha"]).write_bytes(b"changed")
            with self.assertRaises(ValueError):
                restore(src, Path(d) / "bad")

    def test_rounding(self):
        self.act()
        self.lines[0]["price"] = "259000.001"
        self.do("calculate", 422, act=self.act_id, lines=self.lines)
        self.lines[0]["price"] = "259000.01"
        self.calc()
        self.login("manager")
        self.do("approve", reason="Принято")
        self.login("finance")
        parts = [
            {"share": "0.5", "recipient": name, "basis": "Владение"}
            for name in ["A", "B"]
        ]
        self.authorize(parts)
        self.do("allocate", 422, parts=parts[:1])
        self.do("allocate", 422, parts=parts)
        self.assertEqual(
            self.do("allocate", parts=parts, confirm=True)["amounts"],
            [12250001, 12250000],
        )

    def test_concurrent(self):
        import concurrent.futures

        self.approved()
        oid = self.issue(245000)
        self.send(oid)
        p = {
            "rev": self.detail()["rev"],
            "id": oid,
            "amount": "245000",
            "version": "1",
            "reference": "R17",
            "currency": "RUB",
            "result": "Проведено",
            "effective": "2027-03-19",
        }
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            codes = list(
                pool.map(
                    lambda _: (
                        self.client.post(
                            "/api/cases/" + self.cid + "/bank", json=p
                        ).status_code
                    ),
                    range(2),
                )
            )
        self.assertEqual(sorted(codes), [200, 409])
        p.pop("rev")
        self.assertTrue(self.do("bank", **p)["duplicate"])
        self.assertEqual(len(self.detail()["ledger"]), 2)

    def test_storage_and_amendment(self):
        self.act(materials=False)
        self.calc()
        self.client.post(
            "/api/upload/" + self.cid, files={"files": ("act.txt", b"evidence")}
        )
        f = self.detail()["files"][0]
        self.do(
            "participant",
            person="A",
            role="Представитель",
            basis="Доверенность",
            since="2026-01-01",
            until="2027-12-31",
        )
        self.do(
            "amend", file=str(f["id"]), object="Квартира", impact="Другое помещение"
        )
        self.login("manager")
        self.do("approve", 422, reason="Преждевременно")
        self.do("amend_decision", id=1, reason="Приложение не относится к делу")
        path = self.home / "files" / f["sha"]
        path.write_bytes(b"wrong")
        self.do("approve", 503, reason="Проверка")
        self.assertFalse(self.detail()["ledger"])
        path.write_bytes(b"evidence")
        self.do("approve", reason="Проверено")
        self.assertEqual(self.detail()["calcs"][0]["documents"], [f["id"]])

    def test_overdraft(self):
        self.approved()
        oid = self.issue(90000)
        self.send(oid)
        self.do("reserve", amount=80000, component="Возмещение", reason="Пересмотр")
        self.assertTrue(self.pay(oid, 90000)["conflict"])
        d = self.detail()
        self.assertEqual(d["balances"][0]["value"], 8000000)
        self.assertTrue(d["messages"] and d["tasks"])

    def test_cross_role_replay(self):
        self.approved()
        for amount in (120000, 125000):
            oid = self.issue(amount)
            self.send(oid)
            self.pay(oid, amount)
        for role in ("manager", "control"):
            self.login(role)
            d = self.detail()
            self.assertEqual(len(self.client.get("/api/cases").json()), 4)
            self.assertEqual(len(d["calcs"]), 1)
            self.assertEqual(len(d["orders"]), 2)
            self.assertNotIn("account", d["orders"][0])
            self.assertEqual(
                sum(m["amount"] for m in d["ledger"] if m["kind"] == "Оплата"),
                -24500000,
            )
            self.assertEqual(d["calcs"][0]["gross"] - d["calcs"][0]["fee"], 24500000)
        self.login("guest")
        self.assertEqual(self.client.get("/api/archive/" + self.cid).status_code, 403)
        self.assertEqual(self.client.get("/api/lookup/" + self.cid).status_code, 403)

    def test_delivery_boundaries(self):
        self.login("adjuster")
        self.assertEqual(self.detail()["balances"], [])
        for bad in (None, -1, "0.001", "NaN"):
            self.do("reserve", 422, amount=bad, component="Юрист", reason="Тест")
        self.do("reserve", 422, amount=0, component="Юрист", reason=" ")
        self.do("reserve", amount=0, component="Юрист", reason="Нет спора")
        self.assertEqual(self.detail()["balances"][0]["value"], 0)
        self.act()
        before = self.detail()["policy"]
        self.do("policy", 422, number="P-" + self.cid, reason="Заменить")
        self.assertEqual(self.detail()["policy"], before)
        self.lines[0]["price"] = -1
        self.do("calculate", 422, lines=self.lines, act=self.act_id)
        self.lines[0]["price"] = 259000
        self.lines[0]["wear"] = "0.1"
        self.assertEqual(self.calc()["total"], 21910000)
        self.assertEqual(
            self.client.get("/api/cases?q=квартира").json()[0]["id"], self.cid
        )
