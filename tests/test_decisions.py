import unittest

from tests import test_app


class Decision(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def test_denial_is_not_a_zero_payout(self):
        w=self.w
        w.act()
        w.calc()
        w.do("decline",403,reason="Сам")
        w.login("manager")
        w.do("decline",422,reason=" ")
        w.do("decline",reason="Ущерб вне покрытия по акту")
        d=w.detail()
        self.assertEqual(d["status"],"Отказано")
        self.assertEqual(d["calcs"][0]["decision"]["verdict"],"declined")
        self.assertEqual(d["calcs"][0]["total"],24500000)
        self.assertEqual(len(d["calcs"][0]["documents"]),1)
        self.assertEqual(d["balances"][0]["value"],0)
        w.login("finance")
        w.do("allocate",422,parts=[])
        w.login("adjuster")
        w.do("calculate",422,act=w.act_id,lines=w.lines)
        w.do("close",reason="Отказ по условиям")
        self.assertEqual(w.detail()["closings"][0]["paid"],0)
        w.login("intake")
        w.client.post("/api/upload/"+w.cid,files={"files":("fact.txt",b"new")}).raise_for_status()
        w.login("manager")
        w.do("reopen",reviewer="reviewer",file=str(w.detail()["files"][-1]["id"]),
             representative="rep@example.invalid", expires="2035-01-01", reason="Уточнение")
        self.assertEqual(w.detail()["stage"],2)
        self.assertEqual(w.detail()["calcs"][0]["decision"]["verdict"],"declined")

    def test_independent_route_snapshot(self):
        w=self.w
        w.act()
        w.calc()
        w.login("manager")
        w.do("approve",reason="Подтверждаю две позиции")
        d=w.detail()
        proof=d["calcs"][0]["route"]
        self.assertEqual(proof["partial"],True)
        self.assertEqual(proof["previous"],0)
        self.assertEqual(proof["requested"],24500000)
        self.assertEqual(proof["event"],d["event"])
        self.assertEqual(proof["limit"],200000000)
        self.assertEqual(proof["accepted"],[1,2])
        self.assertEqual(proof["excluded"],[3])
        self.assertEqual(proof["role"],"manager")
        self.assertEqual(proof["version"],"М1")
        w.login("adjuster")
        w.do("reserve",amount=180000,component="Возмещение",reason="Обновление")
        self.assertNotIn("route", w.detail()["calcs"][0])
        w.login("manager")
        self.assertEqual(w.detail()["calcs"][0]["route"],proof)

    def test_event_ceiling_across_three_policies(self):
        w=self.w
        for i in range(1,4):
            w.cid="CL1700"+str(i)
            if i>1:
                w.login("manager")
                w.do("link_event",source="CL17001",reason="Прорыв трубы")
            w.act(800000)
            w.calc()
            w.login("manager")
            w.do("approve",422 if i==3 else 200,reason="Решение")
        last=w.detail()["calcs"][0]
        self.assertIsNone(last["decision"])
        self.assertEqual(w.detail()["balances"],[])
        self.assertGreater(w.detail()["route_preview"]["requested"]+w.detail()["route_preview"]["previous"],
                           w.detail()["route_preview"]["limit"])
