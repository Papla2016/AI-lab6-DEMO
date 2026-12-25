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

    def test_deferred_and_duplicate(self):
        self.initialize()
        w=self.w
        self.queue("duplicate")
        self.tick()
        w.do("reserve",amount=60000,component="Возмещение",reason="Ошибка оценки")
        self.clock+=60
        self.tick()
        d=w.detail()
        self.assertEqual(d["exchange"][0]["state"],"Разбор")
        w.do("reserve",amount=245000,component="Возмещение",reason="Уточнение")
        w.do("post_confirmed",id=d["deferred"][0]["id"],reason="Резерв восстановлен")
        with patch.object(self.bank,"post",wraps=self.bank.post) as spy:
            self.tick()
            self.assertNotIn("/v1/orders",[c.args[0] for c in spy.call_args_list])
        self.assertEqual(w.detail()["exchange"][0]["processed"],2)
        self.assertEqual(w.detail()["exchange"][0]["state"],"Завершено")
        self.assertEqual(w.detail()["balances"][0]["value"],17500000)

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

    def test_restore_with_late_confirmation(self):
        from opora.archive import backup, restore
        from opora.core import connect
        from opora.exchange import poll
        self.initialize()
        self.queue("paid")
        self.tick()
        src, dst = self.store / "copy", self.store / "dr"
        backup(self.w.home, src)
        self.clock += 60
        self.assertEqual(len(restore(src, dst)["pending"]), 1)
        with patch.object(self.bank, "post", wraps=self.bank.post) as spy:
            poll(dst, self.bank)
            spy.assert_not_called()
            from opora.exchange import reconcile
            report = reconcile(dst, self.bank, resume=False)
            self.assertEqual(report["confirmed"], 1)
            self.assertTrue((dst / "exchange.paused").exists())
            reconcile(dst, self.bank, resume=True)
            self.assertFalse((dst / "exchange.paused").exists())
            poll(dst, self.bank)
            self.assertNotIn("/v1/orders", [c.args[0] for c in spy.call_args_list])
        with connect(dst, False) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM ledger WHERE kind='Оплата'").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT value FROM balances").fetchone()[0], 17500000)

    def test_restore_with_missing_operation(self):
        from opora.archive import backup, restore
        self.initialize()
        src, dst = self.store / "copy", self.store / "dr"
        backup(self.w.home, src)
        self.queue("paid")
        self.tick()
        restore(src, dst)
        self.assertTrue((dst / "exchange.paused").exists())
        from opora.exchange import reconcile
        result = reconcile(dst, self.bank, resume=True)
        self.assertEqual(result["unknown"], 1)
        self.assertTrue((dst / "exchange.paused").exists())

    def test_return_in_historical_report(self):
        self.initialize()
        self.queue("returned")
        self.tick()
        self.clock += 60
        self.tick()
        report = self.w.do("report", cutoff="2099-01-01", mode="Пересчитано")
        self.assertEqual(report["totals"]["Оплачено"], 7000000)
        self.assertEqual(report["totals"]["Возвращено банком"], 7000000)
        self.assertEqual(report["totals"]["Возмещение"], 17500000)

    def test_return_pending_closure(self):
        self.initialize()
        self.queue("returned",245000)
        self.tick()
        self.clock+=3
        self.tick()
        w=self.w
        self.assertEqual(w.detail()["orders"][0]["state"],"Проведено")
        self.assertNotEqual(w.detail()["exchange"][0]["state"],"Завершено")
        w.login("adjuster")
        w.do("close",422,reason="Ожидается результат")
        self.clock+=5
        self.tick()
        w.do("close",422,reason="Ожидается разбор")
        self.assertTrue(w.detail()["returns"])

    def test_bad_account_rejected_at_source(self):
        self.initialize()
        w=self.w
        w.do("order",422,allocation=w.aid,amount=1000,account="TEST-",intent="reject")
        oid=w.issue(1000)
        w.do("replace",422,id=oid,account="TEST-",reason="Пустые реквизиты")
        self.assertEqual(w.detail()["orders"][0]["state"],"Проверка")

    def test_restore_refuses_damaged_bundle(self):
        from opora.archive import backup,restore
        self.initialize()
        self.queue("paid")
        src, dst = self.store / "copy", self.store / "dr"
        backup(self.w.home,src)
        next((src/"files").iterdir()).write_bytes(b"modified")
        with self.assertRaises(ValueError):
            restore(src,dst)
        self.assertFalse(dst.exists())

    def test_reply_history_regression_blocks_resume(self):
        from opora.archive import backup,restore
        from opora.exchange import reconcile
        self.initialize()
        self.queue("paid")
        self.tick()
        self.clock+=60
        self.tick()
        src, dst = self.store / "copy", self.store / "dr"
        backup(self.w.home,src)
        restore(src,dst)
        self.clock-=60
        report=reconcile(dst,self.bank,resume=True)
        self.assertFalse(report["resumed"])
        self.assertTrue((dst/"exchange.paused").exists())
