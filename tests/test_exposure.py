import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from tests import test_app


class Exposure(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def estimate(self, name, amount, same=True):
        w = self.w
        w.login("adjuster")
        if not w.detail()["policy"]:
            w.do("policy", number="P-CL17001", reason="Тот же договор", shared=same)
        w.do("assign", expert="expert", reason="Осмотр")
        w.login("expert")
        w.client.post("/api/upload/" + w.cid, files={"files": ("test.txt", b"proof")}).raise_for_status()
        w.do("act", visit="2027-03-16", facts="Вода", cause="Стояк", statement="Залив",
             lines=[{"object": "Помещение", "name": name, "unit": "шт", "price": amount, "qty": 1}])
        w.login("adjuster")
        return {"act": w.detail()["acts"][-1]["id"],
                "lines": [{"price": amount, "included": True, "reason": "Залив"}]}

    def test_limit_and_franchise_race(self):
        w = self.w
        first = self.estimate("Пол", 700000, False)
        w.do("calculate", **first)
        w.cid = "CL17002"
        w.login("manager")
        w.do("link_event", source="CL17001", reason="То же событие")
        second = self.estimate("Стена", 500000)
        w.do("calculate", **second)
        w.login("manager")
        gate = Barrier(2)
        def approve(cid):
            path = "/api/cases/" + cid
            rev = w.client.get(path).json()["rev"]
            gate.wait(timeout=10)
            r = w.client.post(path + "/approve", json={"rev": rev, "reason": "Принято"})
            return r.status_code, cid
        with ThreadPoolExecutor(2) as pool:
            outcomes = sorted(pool.map(approve, ["CL17001", "CL17002"]))
        self.assertEqual([x[0] for x in outcomes], [200, 409])
        w.cid = outcomes[1][1]
        w.login("adjuster")
        w.do("calculate", **(first if w.cid == "CL17001" else second))
        w.login("manager")
        w.do("approve", reason="Расчёт обновлён")
        totals = []
        for cid in ["CL17001", "CL17002"]:
            w.cid = cid
            totals.append(w.detail()["calcs"][-1])
            w.do("link_event", 422, source="CL17003", reason="Нельзя изменить")
        self.assertEqual(sum(t["fee"] for t in totals), 1500000)
        self.assertEqual(sum(t["total"] for t in totals), 90000000)

    def test_overlapping_positions_across_cases(self):
        w = self.w
        first = self.estimate("Пол", 700000, False)
        w.do("calculate", **first)
        w.login("manager")
        w.do("approve", reason="Подтверждено")
        w.cid = "CL17002"
        w.login("adjuster")
        w.do("policy", 422, number="P-CL17001", reason="Нет связи", shared=True)
        w.login("manager")
        w.do("link_event", source="CL17001", reason="То же событие")
        second = self.estimate(" ПОЛ  ", 800000)
        w.do("calculate", 422, **second)
        self.assertFalse(w.detail()["calcs"])
