"""Partial §6.3 profile, isolated synthetic data, loopback HTTP."""

import asyncio
import hashlib
import math
import os
import random
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

from opora.core import init


def prepare(home):
    init(home)
    content = b"Test document"
    sha = hashlib.sha256(content).hexdigest()
    (home / "files" / sha).write_bytes(content)
    with sqlite3.connect(home / "base.db") as db:
        db.executemany(
            "INSERT INTO cases(id,dept,description,expert) VALUES(?,'Центр','Тестовый объект',?)",
            ((f"D{i}", f"ex{i}" if i < 10 else None) for i in range(239996)),
        )
        db.execute(
            "INSERT INTO files(cid,sha,actor,name) SELECT id,?,'intake','seed.txt' FROM cases",
            (sha,),
        )
        for i in range(120):
            login = f"ex{i}" if i < 10 else f"man{i}"
            db.execute(
                "INSERT INTO users(login,role,dept) VALUES(?,?,'Центр')",
                (login, "expert" if i < 10 else "manager"),
            )
            db.execute(
                "INSERT INTO sessions VALUES(?,?,?,unixepoch()+600)",
                (str(i), login, "load"),
            )


async def profile(url):
    rng = random.Random(17)
    errors = []
    durations = []
    async with httpx.AsyncClient(
        base_url=url,
        timeout=20,
        limits=httpx.Limits(max_connections=150),
        trust_env=False,
    ) as client:
        for i in range(100):
            try:
                if (await client.get("/")).is_success:
                    break
            except httpx.ConnectError:
                pass
            await asyncio.sleep(0.1)
        else:
            raise RuntimeError("No server")

        async def hit(i):
            headers = {"Cookie": f"sid={i}", "X-CSRF": "load"}
            try:
                if i < 10:
                    r = await client.post(
                        f"/api/upload/D{i}",
                        headers=headers,
                        files={"files": ("test.txt", b"x" * 65536)},
                    )
                    assert r.json()[0]["result"] == "Принят"
                else:
                    for _ in range(10):
                        cid = f"D{rng.randrange(239996)}"
                        t = time.perf_counter()
                        r = await client.get("/api/lookup/" + cid, headers=headers)
                        full = (time.perf_counter() - t) * 1000
                        assert r.status_code == 200 and r.json()["id"] == cid
                        server = float(r.headers["server-timing"].split("=")[1])
                        durations.append((full, server, full - server))
            except (httpx.HTTPError, AssertionError, LookupError, ValueError) as e:
                errors.append(str(e))

        await asyncio.gather(*(hit(i) for i in range(120)))
    print("searches", len(durations), "worker errors", len(errors), errors[:3])
    for name, q in zip(["client", "server", "residual"], zip(*durations)):
        print(
            name,
            "ms p50 p95 max",
            round(statistics.median(q), 2),
            round(sorted(q)[math.ceil(0.95 * len(q)) - 1], 2),
            round(max(q), 2),
        )
    assert not errors and len(durations) == 1100


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d, socket.socket() as sock:
        prepare(Path(d))
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "opora.app:app",
                "--no-access-log",
                "--fd",
                str(sock.fileno()),
            ],
            pass_fds=(sock.fileno(),),
            env={**os.environ, "OPORA_HOME": d},
        )
        try:
            asyncio.run(profile(f"http://127.0.0.1:{port}"))
        finally:
            proc.terminate()
            proc.wait()
