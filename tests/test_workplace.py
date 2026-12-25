import unittest

from tests import test_app


class Workplace(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def get(self, view, **filters):
        response = self.w.client.get("/api/work/" + view, params=filters)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_deadline_and_delegation(self):
        w = self.w
        w.login("manager")
        params = dict(title="Проверить опись", assignee="adjuster", due="2025-03-16")
        w.do("task", 422, **{**params, "assignee": "north"})
        task = w.do("task", **params)["id"]
        self.assertEqual(self.get("tasks", state="Просрочено")["total"], 1)
        w.login("reviewer")
        w.do("complete", 403, id=task, reason="Нет прав")
        self.assertEqual(self.get("tasks", state="Просрочено")["total"], 0)
        w.login("manager")
        w.do("delegate", id=task, assignee="reviewer", reason="Замещение")
        w.login("reviewer")
        entry = self.get("tasks", state="Просрочено")["items"][0]
        self.assertEqual(entry["due"], params["due"])
        self.assertEqual(entry["assignee"], "reviewer")
        w.do("complete", id=task, reason="Сверено")
        w.do("complete", 422, id=task, reason="Повтор")
        self.assertEqual(self.get("tasks", state="Просрочено")["total"], 0)
        self.assertEqual(self.get("tasks", state="Выполнено")["total"], 1)

    def test_registers_and_access(self):
        w = self.w
        w.act()
        w.calc()
        w.login("manager")
        pending = self.get("approvals")
        self.assertEqual(pending["total"], 1)
        self.assertEqual(pending["items"][0]["total"], 24500000)
        self.assertEqual(self.get("documents")["total"], 1)
        w.do("approve", reason="Проверено")
        self.assertEqual(self.get("approvals")["total"], 0)
        self.assertEqual(self.get("portfolio")["totals"]["reserve"], 24500000)
        w.login("north")
        for view in ["documents", "approvals", "tasks", "payments", "portfolio"]:
            self.assertEqual(self.get(view)["total"], 0)
        for role in ["guest", "intake", "admin"]:
            w.login(role)
            for view in ["approvals", "payments", "portfolio"]:
                self.assertEqual(w.client.get("/api/work/" + view).status_code, 403)

    def test_cash_and_pages(self):
        w = self.w
        w.approved()
        x = w.issue(70000)
        w.send(x)
        w.pay(x, 70000)
        w.issue(10000)
        w.login("control")
        page = self.get("payments", size=1, page=2)
        self.assertEqual(page["total"], 2)
        self.assertNotIn("account", page["items"][0])
        self.assertNotIn("op", page["items"][0])
        self.assertEqual(self.get("payments", state="Проведено")["total"], 1)
        totals = self.get("portfolio", q=w.cid)["totals"]
        self.assertEqual(totals["paid"], 7000000)
        self.assertEqual(totals["reserve"], 17500000)
        self.assertEqual(totals["pending"], 1000000)
        self.assertEqual(self.get("portfolio", start="2027-03-16")["total"], 0)

    def test_owner_block_and_transfer(self):
        w = self.w
        w.login("manager")
        w.do("task",title="Акт",due="2024-01-03",assignee="adjuster")
        w.login("admin")
        w.client.post("/api/users/adjuster").raise_for_status()
        w.login("manager")
        entries = self.get("tasks", state="Без исполнителя")["items"]
        self.assertEqual(len([x for x in entries if x["cid"]==w.cid]),2)
        for assignee in ("north","adjuster","finance"):
            w.do("handover",422,assignee=assignee,reason="Отпуск")
        rev = w.detail()["rev"]
        w.do("handover",assignee="reviewer",reason="Отпуск")
        w.do("handover",409,rev=rev,assignee="reviewer",reason="Отпуск")
        w.do("accept_work",403,reason="Подтверждаю")
        w.login("reviewer")
        d = w.detail()
        self.assertEqual(d["owner"],"reviewer")
        self.assertEqual(d["work"][0]["due"],"2024-01-03")
        self.assertEqual(d["handover"][-1]["previous"],"adjuster")
        self.assertEqual(d["handover"][-1]["reason"],"Отпуск")
        self.assertEqual(self.get("tasks",state="К приёму")["total"],1)
        w.do("accept_work",reason="Срок учтён")
        w.do("accept_work",422,reason="Повтор")
        self.assertEqual(self.get("tasks",state="К приёму")["total"],0)
        self.assertEqual(self.get("tasks",state="Просрочено")["total"],1)

    def test_event_history(self):
        w = self.w
        w.login("manager")
        for cid in ["CL17002","CL17003"]:
            w.cid=cid
            initial = w.detail()
            w.do("link_event",source="CL17001",reason="Залив")
            w.do("unlink_event",reason="Адрес не совпал")
            after=w.detail()
            self.assertEqual(after["event"], initial["event"])
            self.assertEqual(len(after["event_history"]),2)
            self.assertEqual(after["balances"],initial["balances"])
            w.do("unlink_event",422,reason="Повтор")

    def test_visits(self):
        w=self.w
        w.login("adjuster")
        w.do("policy", number="P-"+w.cid,reason="Проверено")
        w.do("assign", expert="expert",reason="Осмотр")
        data={"start":"2027-03-16T08:30:00+03:00","end":"2027-03-16T11:00:00+03:00","reason":"Доступ"}
        w.do("schedule",422,**{**data,"start":"2027-03-16T08:30"})
        w.do("schedule",422,**{**data,"end":data["start"]})
        before=w.detail()["received"]
        first=w.do("schedule",**data)["id"]
        w.login("expert")
        self.assertEqual(w.detail()["visits"][0]["start_utc"],"2027-03-16T05:30:00+00:00")
        w.do("confirm_visit",id=first)
        w.login("adjuster")
        second=w.do("schedule",**{**data,"start":"2027-03-16T09:00:00+03:00","reason":"По просьбе клиента"})["id"]
        w.login("expert")
        w.do("confirm_visit",422,id=first)
        w.do("confirm_visit",id=second)
        w.do("cancel_visit",id=second,reason="Нет доступа")
        d=w.detail()
        self.assertEqual(d["received"],before)
        self.assertEqual([x["state"] for x in d["visits"]],["Перенесён","Отменён"])
        self.assertEqual(d["visits"][1]["cancellation"],"Нет доступа")
        self.assertTrue(d["visits"][0]["confirmed"])
