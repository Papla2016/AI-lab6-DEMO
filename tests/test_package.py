import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from checks import package


class Package(unittest.TestCase):
    def test_isolated_reset(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            neighbor = folder / "second"
            neighbor.mkdir()
            (neighbor / "sentinel").write_bytes(b"untouched")
            series = folder / "first"
            runs = []
            for _ in range(2):
                run = package.reset(series)
                self.assertEqual((series / "current").resolve(), run.resolve())
                self.assertTrue(run.is_dir())
                data = (run / "package.json").read_bytes()
                entries = json.loads(data)["cases"]
                self.assertEqual(set(entries), set(package.SCHEDULES))
                for cid, item in entries.items():
                    self.assertEqual(len({p["role"] for p in item["participants"]}), 6)
                    self.assertEqual(item["files"][0]["actor"], "expert")
                    self.assertTrue(item["files"][0]["at"])
                    self.assertEqual(item["balances"][0]["value"], 0)
                    self.assertEqual(item["paid"], sum(package.SCHEDULES[cid][2]) * 100)
                    self.assertEqual(item["formula"]["total"], item["paid"])
                runs.append((run, hashlib.sha256(data).hexdigest()))
            self.assertNotEqual(runs[0][0], runs[1][0])
            for i, (run, sha) in enumerate(runs):
                log = json.loads((run / "reset.json").read_text())
                self.assertEqual(log["previous"], runs[i - 1][0].name if i else None)
                self.assertEqual(log["sha256"], sha)
                self.assertEqual(
                    hashlib.sha256((run / "package.json").read_bytes()).hexdigest(), sha
                )
            with self.assertRaises(ValueError):
                package.reset(neighbor)
            self.assertEqual(list(neighbor.iterdir()), [neighbor / "sentinel"])
            self.assertEqual((neighbor / "sentinel").read_bytes(), b"untouched")
