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
