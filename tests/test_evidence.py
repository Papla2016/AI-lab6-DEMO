import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor

from tests import test_app


class Evidence(unittest.TestCase):
    def setUp(self):
        self.w = test_app.Workflow()
        self.w.setUp()
        self.addCleanup(self.w.doCleanups)

    def test_initial_duplicate(self):
        w = self.w
        w.login("adjuster")
        w.do("policy", number="P-" + w.cid, reason="Подтверждён")
        w.do("assign", expert="expert", reason="Срочно")
        w.login("expert")
        w.do("act", visit="2027-03-16", facts="Вода", cause="Стояк", statement="Залив",
            lines=[dict(name=name, object="Помещение", price=80000, unit="шт", qty=1)
                   for name in ("Пол", " П-ОЛ ")])
        w.login("adjuster")
        act = w.detail()["acts"][0]["id"]
        lines = [dict(included=True, price=80000, reason="Включено") for _ in range(2)]
        w.do("calculate", 422, act=act, lines=lines)
        self.assertFalse(w.detail()["calcs"])
        lines[1].update(included=False, reason="Повтор строки 1")
        self.assertEqual(w.do("calculate", act=act, lines=lines)["total"], 6500000)

    def test_author_becomes_manager(self):
        w = self.w
        w.act()
        w.calc()
        with sqlite3.connect(w.home / "base.db") as db:
            db.execute("UPDATE users SET role='manager' WHERE login='adjuster'")
        self.assertEqual(w.client.get("/api/me").json()["role"], "manager")
        result = w.do("approve", 403, reason="Сам")
        self.assertIn("Автору", result["detail"])
        self.assertIsNone(w.detail()["calcs"][0]["decision"])
        self.assertFalse(w.detail()["ledger"])

    def test_corrupted_download(self):
        w = self.w
        w.act()
        f = w.detail()["files"][0]
        (w.home / "files" / f["sha"]).write_bytes(b"tamper")
        self.assertEqual(w.client.get(f"/api/files/{f['id']}").status_code, 503)

    def revision(self, fid, content, reason="Уточнение"):
        w = self.w
        return w.client.post("/api/upload/" + w.cid, files={"files": ("same.txt", content)},
                             data={"previous": fid, "reason": reason})

    def test_document_chain(self):
        w = self.w
        w.act()
        fid = w.detail()["files"][0]["id"]
        self.assertEqual(self.revision(fid, b"wrong", "").status_code, 422)
        self.assertEqual(self.revision(9999999, b"wrong").status_code, 403)
        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda x:self.revision(fid, x).status_code, (b"new", b"racing")))
        self.assertEqual(sorted(outcomes), [200, 409])
        first, second = w.detail()["files"]
        self.assertEqual((first["version"], second["version"]), (1, 2))
        self.assertEqual(second["previous"], fid)
        self.assertEqual(second["reason"], "Уточнение")
        self.assertEqual(w.client.get(f"/api/files/{fid}").content, b"proof")
        w.calc()
        w.login("manager")
        w.do("approve", reason="Учтено")
        self.assertEqual(w.detail()["calcs"][-1]["documents"], [second["id"]])
        w.login("adjuster")
        self.assertEqual(self.revision(second["id"], b"invalid").status_code, 409)
        self.assertEqual(len(w.detail()["files"]), 2)
