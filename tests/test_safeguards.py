import unittest

from tests import test_app


class Safeguards(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def reopened(self, additions, old=True):
        w = self.w
        w.cid = "CL17003"
        w.approved(80000)
        oid = w.issue(80000)
        w.send(oid)
        w.pay(oid, 80000)
        w.login("adjuster")
        w.do("close", reason="Выполнено")
        w.login("intake")
        w.client.post("/api/upload/" + w.cid, files={"files": ("more.txt", b"new evidence")}).raise_for_status()
        w.login("manager")
        w.do("reopen", reviewer="reviewer", reason="Скрытый ущерб",
             file=str(w.detail()["files"][-1]["id"]), representative="rep@example.invalid",
             expires="2035-01-01")
        w.login("reviewer")
        act = w.detail()["acts"][0]["body"]
        rows = act["lines"] if old else []
        for line in rows:
            line["price"] //= 100
        if additions:
            rows.reverse()
            if old:
                rows[1]["name"] = "   ШКАФ  "
                rows[1]["price"] += 1
            rows.extend(additions)
        w.do("assign", expert="expert", reason="Дополнительный осмотр")
        w.login("expert")
        w.do("act", **{**act, "lines": rows})
        w.login("reviewer")
        return {"act": w.detail()["acts"][-1]["id"],
                "lines": [{"included": x["name"] != "Обогреватель", "price": x["price"],
                           "reason": "Проверено"} for x in rows],
                "compared": True}

    def test_paid_act_cannot_be_claimed_twice(self):
        p = self.reopened([])
        w = self.w
        w.do("calculate", 422, **p)
        self.assertEqual(len(w.detail()["calcs"]), 1)
        self.assertEqual(w.detail()["balances"][0]["value"], 0)
        self.assertEqual(len(w.detail()["orders"]), 1)

    def test_mixed_act_repriced_and_reordered(self):
        p = self.reopened([dict(name="Перекрытие", object="Помещение", price=9000, qty=1, unit="шт")])
        w = self.w
        w.do("calculate", 422, **p)
        for part in p["lines"][:-1]:
            part["included"] = False
        self.assertEqual(w.do("calculate", **p)["total"], 900000)
        w.login("manager")
        w.do("approve", reason="Только новый ущерб")
        self.assertEqual(w.detail()["balances"][0]["value"], 900000)

    def test_review_needs_comparison(self):
        p = self.reopened([dict(name="Пол", object="Помещение", price=80000, qty=1, unit="шт")], False)
        w = self.w
        w.do("calculate", 422, **{**p, "compared": False})
        self.assertEqual(w.do("calculate", **p)["total"], 8000000)

    def test_order_retry(self):
        w = self.w
        w.approved()
        p = dict(allocation=w.aid, amount=70000, account="TEST-A", intent="tranche-one")
        rev = w.detail()["rev"]
        a = w.do("order", **p)
        self.assertEqual(w.do("order", **p)["id"], a["id"])
        self.assertEqual(w.do("order", rev=rev, **{**p, "amount": "70000.00"})["id"], a["id"])
        self.assertEqual(w.detail()["rev"], rev + 1)
        w.do("order", 409, **{**p, "amount": 70001})
        w.do("order", 409, **{**p, "account": "TEST-B"})
        b = w.do("order", **{**p, "intent": "tranche-two"})
        self.assertNotEqual(a["id"], b["id"])
        w.do("order", 422, **{**p, "amount": 105001, "intent": "too-large"})
        self.assertEqual(len(w.detail()["orders"]), 2)

    def test_missing_intent(self):
        w = self.w
        w.approved()
        w.do("order", 422, allocation=w.aid, amount=70000, account="TEST-A")
        self.assertFalse(w.detail()["orders"])

    def test_concurrent_intents(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        w = self.w
        w.approved()
        def race(intents, amount):
            gate = Barrier(2)
            rev = w.detail()["rev"]
            def submit(key):
                gate.wait(timeout=10)
                return w.client.post("/api/cases/" + w.cid + "/order", json=dict(
                    allocation=w.aid, account="TEST-A", amount=amount, intent=key, rev=rev))
            with ThreadPoolExecutor(2) as pool:
                return list(pool.map(submit, intents))
        a, b = race(["same", "same"], 70000)
        self.assertEqual([a.status_code, b.status_code], [200, 200])
        self.assertEqual(a.json()["id"], b.json()["id"])
        both = race(["second", "third"], 175000)
        self.assertEqual(sorted(r.status_code for r in both), [200, 409])
        self.assertEqual(sum(o["amount"] for o in w.detail()["orders"]), 24500000)
        w.do("order", 422, intent="extra", amount="0.01", allocation=w.aid, account="TEST-A")
