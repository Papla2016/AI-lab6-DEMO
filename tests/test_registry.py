import sqlite3
import unittest

from tests.test_app import Workflow


class Registry(unittest.TestCase):
    setUp = Workflow.setUp
    login = Workflow.login

    def test_registry_access(self):
        self.assertEqual(self.client.get("/api/registry").status_code, 401)
        self.login("manager")
        result = self.client.get("/api/registry").json()
        self.assertEqual(result["scope_total"], 4)
        self.assertEqual(result["total"], 4)
        self.assertEqual(sum(s["count"] for s in result["statuses"]), 4)
        self.assertEqual(self.client.get("/api/registry", params={"q": "КВАРТИРА"}).json()["total"], 1)
        self.assertEqual(self.client.get("/api/registry", params={"status": "Закрыто"}).json()["total"], 0)
        self.login("north")
        self.assertEqual(self.client.get("/api/registry").json()["scope_total"], 0)
        self.login("admin")
        self.assertEqual(self.client.get("/api/registry").status_code, 403)

    def test_registry_pagination_and_privacy(self):
        with sqlite3.connect(self.home / "base.db") as db:
            db.execute("UPDATE cases SET expert='expert' WHERE id='CL17002'")
        self.login("expert")
        data = self.client.get("/api/registry").json()
        self.assertEqual([x["id"] for x in data["items"]], ["CL17002"])
        self.assertNotIn("contact", data["items"][0])
        self.assertEqual(self.client.get("/api/registry", params={"q": "client2@example.invalid"}).json()["total"], 0)
        self.login("control")
        self.assertEqual(self.client.get("/api/registry", params={"q": "client2@example.invalid"}).json()["total"], 0)
        self.login("manager")
        first = self.client.get("/api/registry", params={"size": 2, "sort": "number"}).json()
        second = self.client.get("/api/registry", params={"size": 2, "sort": "number", "page": 2}).json()
        self.assertEqual([x["id"] for x in first["items"] + second["items"]], ["CL17001", "CL17002", "CL17003", "CL17004"])
        self.assertEqual(self.client.get("/api/registry", params={"size": 101}).status_code, 422)
        self.assertEqual(self.client.get("/api/registry", params={"sort": "id; DROP TABLE cases"}).status_code, 422)


del Workflow
