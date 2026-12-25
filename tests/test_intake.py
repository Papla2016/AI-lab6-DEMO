import unittest
from concurrent.futures import ThreadPoolExecutor

from tests import test_app


class Intake(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)
        self.w.login("intake")
        self.msg={"contact":"test@example.invalid", "description":"Вода в офисе", "external":"ITEM-17",
                  "received":"2027-03-16", "start":"2027-03-14", "amount":"12000", "source":"Реестр"}

    def submit(self,**changes):
        return self.w.client.post("/api/cases",json={**self.msg,**changes})

    def test_delivery_change_control(self):
        w=self.w
        with ThreadPoolExecutor(2) as pool:
            deliveries=[r.json() for r in pool.map(lambda _:self.submit(),range(2))]
        self.assertEqual(deliveries[0]["id"],deliveries[1]["id"])
        w.cid=deliveries[0]["id"]
        self.assertTrue(self.submit(description="Вода  в офисе",amount="12000.00").json()["duplicate"])
        self.assertEqual(self.submit(amount="11999.99").status_code,409)
        self.assertEqual(self.submit(description="Протечка").status_code,409)
        d=w.detail()
        self.assertEqual([x["result"] for x in d["deliveries"]],["Принято","Повтор","Повтор","Конфликт","Конфликт"])
        self.assertNotEqual(d["deliveries"][3]["normalized"],d["deliveries"][0]["normalized"])
        self.assertEqual(d["deliveries"][1]["normalized"],d["deliveries"][0]["normalized"])
        self.assertFalse(d["balances"] if "balances" in d else [])
        w.do("review_delivery",403,id=d["deliveries"][-1]["id"],choice="Изменить",reason="Нет полномочий")
        w.login("manager")
        diff=d["deliveries"][-2]["id"]
        edit=d["deliveries"][-1]["id"]
        w.do("review_delivery",422,id=diff,choice="Изменить",reason="Сумма изменилась")
        w.do("review_delivery",id=diff,choice="Сохранить",reason="Неверная сумма")
        w.do("review_delivery",409,rev=d["rev"],id=edit,choice="Изменить",reason="Уточнение")
        w.do("review_delivery",id=edit,choice="Изменить",reason="Уточнение")
        self.assertEqual(w.detail()["description"],"Протечка")
        self.assertEqual(w.detail()["deliveries"][0]["body"]["description"],"Вода в офисе")
        self.assertEqual(w.detail()["deliveries"][-1]["reviewer"],"manager")
        w.login("intake")
        self.assertTrue(self.submit(description="Протечка").json()["duplicate"])
        self.assertTrue(self.submit().json()["duplicate"])
        self.assertEqual(w.detail()["description"],"Протечка")
        self.assertNotEqual(self.submit(source="Оператор").json()["id"],w.cid)
        w.login("control")
        self.assertNotIn("deliveries",w.detail())
        self.assertNotIn("test@example.invalid",str(w.detail()))

    def test_service_queue(self):
        w=self.w
        def submit():
            return w.client.post("/api/inquiries",json={"text":"Запрос по иному виду","external":"123"})
        first=submit()
        self.assertEqual(first.status_code,200)
        ref=first.json()["id"]
        self.assertEqual(submit().json()["id"],ref)
        self.assertEqual(w.client.get("/api/registry").json()["total"],4)
        w.login("manager")
        url=f"/api/inquiries/{ref}"
        w.client.post(url,json={"reason":"Ошибочное обращение"}).raise_for_status()
        self.assertEqual(w.client.post(url,json={"reason":"Повтор"}).status_code,409)
        w.login("intake")
        result=w.client.get("/api/inquiries",params={"q":ref}).json()["items"][0]
        self.assertEqual((result["text"],result["resolution"]),("Запрос по иному виду","Ошибочное обращение"))
        self.assertEqual(w.client.get("/api/work/payments").status_code,403)
        w.login("north")
        self.assertFalse(w.client.get("/api/inquiries").json()["items"])
        w.login("expert")
        self.assertEqual(w.client.get("/api/inquiries").status_code,403)
