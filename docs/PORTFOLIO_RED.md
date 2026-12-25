# Открытые проверки REQ-076 и REQ-130

Перед остановкой разработки обе проверки дали FAIL. Зафиксирован исходный код воспроизведения для продолжения TDD. Эти два требования не закрыты. Для повтора скопируйте блок в tests/test_portfolio.py и запустите python -m unittest tests.test_portfolio.

~~~python
import unittest

from tests import test_app


class Portfolio(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def test_decision_confirmation_and_registration(self):
        w=self.w
        w.approved()
        day=w.detail()["calcs"][0]["decision"]["at"][:10]
        url="/api/work/portfolio"
        def view(period,date):
            r=w.client.get(url,params=dict(period=period,start=date,end=date))
            r.raise_for_status()
            return r.json()
        self.assertEqual(view("received","2027-03-15")["total"],4)
        self.assertEqual(view("decision",day)["total"],1)
        self.assertEqual(view("confirmation",day)["total"],0)
        for amount in (70000,10000):
            oid=w.issue(amount)
            w.send(oid)
            w.pay(oid,amount)
        paid_day=w.detail()["ledger"][-1]["registered"][:10]
        snapshot=view("confirmation",paid_day)
        self.assertEqual(snapshot["total"],1)
        self.assertEqual(snapshot["totals"]["paid"],8000000)
        self.assertEqual(w.client.get(url,params={"period":"other"}).status_code,422)

    def test_snapshot_is_immutable_and_scoped(self):
        w=self.w
        w.login("intake")
        for i in range(3):
            msg=dict(contact="sample@example.invalid",description="Проверка дат",external=str(i),
                     received=f"2027-0{i+2}-15")
            w.cid=w.client.post("/api/cases",json=msg).json()["id"]
        w.login("finance")
        w.do("reserve",component="Юрист",amount=12000,reason="Оценка")
        w.do("receipt",amount=9000,ref="REF-X",effective="2027-04-04")
        args={"q":"Проверка дат","start":"2027-02-01","end":"2027-04-30","period":"received"}
        def save():
            r=w.client.post("/api/portfolio",params=args,json={})
            self.assertEqual(r.status_code,200)
            return "/api/portfolio/"+str(r.json()["id"])
        first=save()
        data=w.client.get(first).json()
        self.assertEqual(data["filters"],args)
        self.assertEqual(len(data["items"]),3)
        self.assertEqual(data["totals"]["unallocated"],1)
        self.assertEqual(data["totals"]["reserve"],1200000)
        self.assertTrue(all(x["event"] and x["rev"] for x in data["items"]))
        self.assertNotIn("sample@example.invalid",str(data))
        w.do("reserve",component="Юрист",amount=18000,reason="Изменение")
        second=save()
        self.assertNotEqual(first,second)
        self.assertEqual(w.client.get(second).json()["totals"]["reserve"],1800000)
        self.assertEqual(w.client.get(first).json(),data)
        w.login("manager")
        self.assertEqual(w.client.get(first).json(),data)
        w.login("north")
        self.assertEqual(w.client.get(first).status_code,403)
        w.login("expert")
        self.assertEqual(w.client.get(first).status_code,403)
~~~
