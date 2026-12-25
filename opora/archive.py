"""Create a restricted case export, or an offline recovery snapshot."""

import hashlib
import json
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from contextlib import closing
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from .core import (
    allow,
    audit,
    getcase,
    now,
    readers,
    row,
    summary,
    tx,
    user,
)

api_archive = APIRouter()


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@api_archive.get("/archive/{cid}")
def archive(cid: str, r: Request):
    with tx(r) as db:
        u = user(db, r)
        allow(u, "manager", "control", "adjuster")
        c = getcase(db, u, cid)
        data = summary(c, u)
        for reader in readers:
            reader(db, u, c, data)
        allowed = {
            "id", "description", "property", "status", "stage", "rev", "owner", "expert",
            "event", "received", "event_from", "event_to", "contact", "sample", "deductible",
            "files", "event_history","visits","handover", "participants", "amendments", "policy", "acts", "calcs", "rights",
            "bills", "balances", "ledger", "orders", "closings", "reviews", "letters",
            "reconciliations", "transfers", "allocations", "messages", "returns", "disputes", "revocations", "recoveries", "receipts", "reports",
        }
        data = {field: value for field, value in data.items() if field in allowed}
        data["excluded"] = [
            "Банковские реквизиты",
            "Ключи обмена",
            "Сеансы пользователей",
        ]
        data["exported"] = now()
        data["by"] = u["login"]
        with (
            tempfile.NamedTemporaryFile(delete=False, suffix=".zip") as tmp,
            zipfile.ZipFile(tmp, "w") as z,
        ):
            for f in data["files"]:
                path = r.app.state.home / "files" / f["sha"]
                if not path.exists() or sha(path) != f["sha"]:
                    f["gap"] = True
                    title = "Восстановить файл №" + str(f["id"])
                    if not row(
                        db,
                        "SELECT 1 FROM tasks WHERE cid=? AND title=?",
                        cid,
                        title,
                    ):
                        db.execute(
                            "INSERT INTO tasks(cid,title,assignee,created) VALUES(?,?,'admin',?)",
                            (cid, title, now()),
                        )
                else:
                    z.write(path, "files/" + f["sha"])
            z.writestr("manifest.json", json.dumps(data, ensure_ascii=False, indent=2))
        audit(db, u["login"], cid, "Выгрузка", "Без банковских реквизитов и ключей")
    return FileResponse(
        tmp.name,
        filename=cid + ".zip",
        background=BackgroundTask(Path(tmp.name).unlink),
    )


def validate(home):
    with closing(sqlite3.connect(home / "base.db")) as db:
        if (
            db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Нарушена целостность базы")
        for (h,) in db.execute("SELECT DISTINCT sha FROM files"):
            if sha(home / "files" / h) != h:
                raise ValueError("Нарушен хеш файла")
        for cid, component, val in db.execute("SELECT * FROM balances"):
            if (
                db.execute(
                    "SELECT sum(amount) FROM ledger WHERE cid=? AND component=?",
                    (cid, component),
                ).fetchone()[0]
                != val
            ):
                raise ValueError("Расхождение остатка " + cid)
        return {
            "cases": db.execute("SELECT count(*) FROM cases").fetchone()[0],
            "pending": [
                x[0]
                for x in db.execute("SELECT id FROM orders WHERE state='Отправлено'")
            ],
        }


def backup(src, dst):
    if not (src / "base.db").is_file():
        raise ValueError("Нет базы")
    dst.mkdir(mode=0o700)
    (dst / "files").mkdir()
    with (
        closing(sqlite3.connect(src / "base.db")) as lock,
        closing(sqlite3.connect(src / "base.db")) as source,
        closing(sqlite3.connect(dst / "base.db")) as target,
    ):
        lock.execute("BEGIN IMMEDIATE")
        source.backup(target)
        target.execute("DELETE FROM sessions")
        target.commit()
        target.execute("PRAGMA journal_mode=DELETE")
        for (h,) in source.execute("SELECT DISTINCT sha FROM files"):
            shutil.copyfile(src / "files" / h, dst / "files" / h)
    manifest = validate(dst)
    manifest.update(
        at=now(),
        hashes={
            str(p.relative_to(dst)): sha(p)
            for p in (dst / "base.db", *(dst / "files").iterdir())
        },
    )
    (dst / "snapshot.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def restore(src, dst):
    if dst.exists() or dst.is_symlink():
        raise FileExistsError(dst)
    with tempfile.TemporaryDirectory(dir=dst.parent) as tmp:
        pending = Path(tmp) / "restoring"
        result = restore_copy(src,pending)
        pending.rename(dst)
        return result


def restore_copy(src,dst):
    manifest = json.loads((src / "snapshot.json").read_text())
    dst.mkdir(mode=0o700)
    (dst / "files").mkdir()
    for name, h in manifest["hashes"].items():
        if name != "base.db" and (
            not name.startswith("files/")
            or name != "files/" + h
            or len(h) != 64
            or any(x not in "abcdef0123456789" for x in h)
        ):
            raise ValueError("Недопустимый путь")
        if (src / name).is_symlink() or sha(src / name) != h:
            raise ValueError("Нарушена целостность копии")
        shutil.copyfile(src / name, dst / name)
        if sha(dst/name) != h:
            raise ValueError("Копия изменилась во время восстановления")
    if not (dst / "base.db").is_file():
        raise ValueError("Нет базы")
    # Even an empty local outbox can be missing transactions after the snapshot.
    (dst / "exchange.paused").touch()
    return validate(dst)


if __name__ == "__main__":
    mode, src, dst = sys.argv[1:]
    print({"backup": backup, "restore": restore}[mode](Path(src), Path(dst)))
