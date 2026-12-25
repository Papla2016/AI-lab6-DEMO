"""Financial acceptance with an independent, persistent synthetic bank."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from tests import test_app


class Bank(unittest.TestCase):
    def setUp(self):
        from bank_mock.app import create
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Path(self.temp.name)
        self.clock = 1000
        self.bank = self.enterContext(TestClient(create(self.store, clock=lambda: self.clock)))

    def test_contract(self):
        body = {"id": 42, "key": "a" * 24, "version": 1, "amount": 5000,
                "account": "TEST-42", "currency": "RUB", "scenario": "delayed"}
        def send(**patches):
            return self.bank.post("/v1/orders", json={**body, **patches})
        self.assertEqual(send(account="REAL").status_code, 422)
        self.assertEqual(send(amount=-1).status_code, 422)
        self.assertEqual(send().status_code, 202)
        self.assertEqual(send(amount=5001).status_code, 409)
        self.assertEqual(send().status_code, 202)
        self.clock += 5
        def status():
            return self.bank.post("/v1/status", json={"key":body["key"]}).json()
        self.assertEqual(status()["events"], [])
        self.clock += 60
        self.assertEqual(len(status()["events"]), 1)
        self.assertEqual(status()["events"][0]["result"], "Проведено")

    def initialize(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.w.app.state.bank_url = "http://bank:8090"
        self.w.approved()

    def queue(self, scenario, amount=70000):
        w = self.w
        oid = w.issue(amount)
        w.login("checker")
        w.do("verify", id=oid)
        w.login("finance")
        return oid, w.do("send", id=oid, scenario=scenario)["key"]

    def tick(self):
        from opora.exchange import poll
        poll(self.w.home, self.bank)

    def test_duplicate_and_timeout(self):
        self.initialize()
        w = self.w
        x, key = self.queue("duplicate")
        w.do("bank", 403, id=x)
        w.do("send", 409, id=x, scenario="declined")
        original = self.bank.post
        def lost_reply(url, **kwargs):
            result = original(url, **kwargs)
            if url == "/v1/orders":
                raise httpx.ReadTimeout("Lost ACK")
            return result
        with patch.object(self.bank, "post", side_effect=lost_reply):
            self.tick()
        self.assertEqual(w.detail()["orders"][0]["state"], "Отправлено")
        self.assertEqual(w.detail()["balances"][0]["value"], 24500000)
        self.clock += 60
        with patch.object(self.bank, "post", wraps=original) as spy:
            self.tick()
            self.assertNotIn("/v1/orders", [c.args[0] for c in spy.call_args_list])
        self.tick()
        self.assertEqual(w.detail()["balances"][0]["value"], 17500000)
        self.assertEqual(len(w.detail()["messages"]), 1)
        self.assertEqual(w.detail()["exchange"][0]["processed"], 2)
        self.assertEqual(w.detail()["exchange"][0]["state"], "Завершено")
        self.assertEqual(len(self.bank.post("/v1/status", json={"key":key}).json()["events"]), 2)

    def test_declined(self):
        self.initialize()
        self.queue("declined")
        self.tick()
        self.clock += 60
        self.tick()
        self.assertEqual(self.w.detail()["orders"][0]["state"], "Отказ")
        self.assertEqual(self.w.detail()["balances"][0]["value"], 24500000)

    def test_return_and_restart(self):
        from bank_mock.app import create
        self.initialize()
        self.queue("returned")
        self.tick()
        self.clock += 60
        self.bank = self.enterContext(TestClient(create(self.store, clock=lambda: self.clock)))
        self.tick()
        self.tick()
        d = self.w.detail()
        self.assertEqual(d["orders"][0]["state"], "Проведено")
        self.assertEqual(d["balances"][0]["value"], 17500000)
        self.assertEqual([x["amount"] for x in d["returns"]], [7000000])
        self.assertTrue(d["tasks"])
        self.assertEqual(len(d["messages"]), 2)

    def test_revocation_before_transport(self):
        self.initialize()
        _, key = self.queue("paid")
        self.w.login("manager")
        self.w.do("revoke_right", id=1, reason="Запрет")
        self.tick()
        self.assertEqual(self.bank.post("/v1/status", json={"key":key}).status_code, 404)
        self.assertEqual(self.w.detail()["exchange"][0]["state"], "Разбор")
