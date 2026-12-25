import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor

from tests import test_app


class Readers(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def test_isolated_read_transactions(self):
        pool = self.w.app.state.readers
        with pool.transaction() as view:
            self.assertEqual(view.execute("SELECT active FROM users WHERE login='expert'").fetchone()[0],1)
            with self.assertRaises(sqlite3.OperationalError):
                view.execute("UPDATE users SET active=0")
            self.w.login("admin")
            self.w.client.post("/api/users/expert").raise_for_status()
            self.assertEqual(view.execute("SELECT active FROM users WHERE login='expert'").fetchone()[0],1)
        with pool.transaction() as view:
            self.assertEqual(view.execute("SELECT active FROM users WHERE login='expert'").fetchone()[0],0)

    def test_session_not_cached(self):
        w=self.w
        w.login("manager")
        sid=w.client.cookies.get("sid")
        def read(_):
            return w.client.get("/api/lookup/CL17001",headers={"Cookie":f"sid={sid}"}).status_code
        with ThreadPoolExecutor(12) as workers:
            self.assertEqual(set(workers.map(read,range(40))),{200})
            w.login("north")
            self.assertEqual(set(workers.map(read,range(40))),{401})
            self.assertEqual(w.client.get("/api/lookup/CL17001").status_code,403)
