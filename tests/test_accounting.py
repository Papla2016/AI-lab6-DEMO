import unittest

from tests import test_app


class Accounting(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def test_reverse_both_or_neither(self):
        w = self.w
        w.login("finance")
        w.do("reserve", amount=12000, component="Эксперт", reason="Счёт")
        w.do("transfer", source="Эксперт", target="Юрист", amount=7000, reason="Перенос")
        src = w.detail()["ledger"][1]["id"]
        w.do("reserve", amount=1000, component="Юрист", reason="Пересмотр")
        w.do("reverse", 422, id=src, reason="Ошибка")
        self.assertEqual(len(w.detail()["ledger"]), 4)
        w.do("reserve", amount=7000, component="Юрист", reason="Исправлено")
        w.do("reverse", id=src, reason="По неверной статье")
        w.do("reverse", 422, id=src, reason="Ещё раз")
        d = w.detail()
        self.assertEqual([x["amount"] for x in d["ledger"][-2:]], [700000,-700000])
        self.assertEqual({x["component"]:x["value"] for x in d["balances"]},
                         {"Эксперт":1200000,"Юрист":0})
        self.assertFalse(d["transfers"][0]["reversible"])
        self.assertNotIn("operation", str(d))

    def test_reconcile(self):
        w = self.w
        w.approved()
        oid = w.issue(70000)
        w.do("reserve", amount=60000, component="Возмещение", reason="Занижено")
        for _ in range(2):
            result = w.do("reconcile")
            self.assertEqual(result["unpaid"], 7000000)
            self.assertEqual(result["commitment"], 24500000)
            self.assertEqual(result["reserve"], 6000000)
        tasks = w.detail()["tasks"]
        self.assertEqual(len(tasks), 1)
        w.do("resolve", 422, id=tasks[0]["id"], reason="Фиктивно")
        w.do("reserve", amount=245000, component="Возмещение", reason="По решению")
        w.do("resolve", id=tasks[0]["id"], reason="Восстановлен")
        w.send(oid)
        w.pay(oid,70000)
        result = w.do("reconcile")
        self.assertEqual((result["commitment"],result["unpaid"],result["issues"]), (17500000,0,[]))
        self.assertEqual(len(w.detail()["reconciliations"]), 3)

    def test_overpayment(self):
        w = self.w
        w.approved()
        oid = w.issue(245000)
        params = dict(id=oid, amount=15000, file=str(w.detail()["files"][0]["id"]), reason="Коррекция износа")
        w.do("overpayment", 403, **params)
        w.login("manager")
        w.do("overpayment", 422, **params)
        w.login("finance")
        w.send(oid)
        w.pay(oid,245000)
        w.login("manager")
        w.do("overpayment", 422, **{**params, "amount":245001})
        aid = w.do("overpayment", **params)["id"]
        w.do("overpayment", 422, **params)
        d = w.detail()
        self.assertEqual(d["balances"][0]["value"],0)
        self.assertEqual(d["recoveries"][0]["amount"],1500000)
        self.assertEqual(d["recoveries"][0]["kind"],"Переплата")
        self.assertEqual(d["recoveries"][0]["debtor"],d["orders"][0]["recipient"])
        w.login("finance")
        w.do("receipt",ref="RETURN-17",amount=15000,effective="2027-03-19")
        w.do("apply_receipt",id=w.detail()["receipts"][0]["id"],recovery=str(aid))
        self.assertEqual(len(w.detail()["ledger"]),2)
        self.assertEqual(w.detail()["receipts"][0]["recovery"],aid)

    def test_no_replace_after_real_confirmation(self):
        w = self.w
        w.approved()
        oid = w.issue(90000)
        w.send(oid)
        w.do("reserve", amount=80000, component="Возмещение", reason="Ниже оплаты")
        self.assertTrue(w.pay(oid, 90000)["conflict"])
        self.assertTrue(w.pay(oid, 90000, "Отказ", reference="other")["conflict"])
        w.do("replace", 422, id=oid, account="TEST-XXX", reason="Повтор")
        self.assertEqual(len(w.detail()["orders"]), 1)

    def test_post_deferred(self):
        w = self.w
        w.approved()
        oid = w.issue(90000)
        w.send(oid)
        w.do("reserve",amount=80000,component="Возмещение",reason="Уточнение")
        self.assertTrue(w.pay(oid,90000)["conflict"])
        d = w.detail()
        mid = d["messages"][0]["id"]
        w.do("post_confirmed",422,id=mid,reason="Недостаточно")
        w.do("reserve",amount=245000,component="Возмещение",reason="Актуализация")
        w.do("post_confirmed",id=mid,reason="Восстановлен резерв")
        w.do("post_confirmed",422,id=mid,reason="Повтор")
        self.assertTrue(w.pay(oid,90000)["duplicate"])
        self.assertEqual(w.detail()["balances"][0]["value"],15500000)
        self.assertEqual(w.detail()["orders"][0]["state"],"Проведено")
        self.assertEqual(len([m for m in w.detail()["ledger"] if m["kind"]=="Оплата"]),1)
