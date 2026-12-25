"""Standalone synthetic bank. No external connectors or outgoing network calls."""
import os
import sqlite3
import time
from contextlib import asynccontextmanager, closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field


class Lookup(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    key: str = Field(pattern=r"^[a-f0-9]{24}$")


class Order(Lookup):
    id: int = Field(gt=0)
    version: int = Field(gt=0)
    amount: int = Field(gt=0, le=100_000_000_000)
    account: str = Field(pattern=r"^TEST-.{1,45}$")
    currency: Literal["RUB"]
    scenario: Literal["paid", "declined", "duplicate", "delayed", "returned"]


def create(home: Path, clock=time.time):
    path = home / "bank.db"

    @asynccontextmanager
    async def lifespan(app):
        home.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS operations(
                key TEXT PRIMARY KEY, payload TEXT NOT NULL, received REAL NOT NULL,
                reference TEXT NOT NULL UNIQUE)""")
        yield

    app = FastAPI(title="Банк · только MOCK", lifespan=lifespan)

    @app.get("/health")
    def health():
        return {"mode": "MOCK"}

    @app.post("/v1/orders", status_code=202)
    def submit(order: Order):
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            payload = order.model_dump_json()
            db.execute("INSERT OR IGNORE INTO operations VALUES(?,?,?,?)",
                       (order.key, payload, clock(), "MOCK-" + uuid4().hex))
            old = db.execute("SELECT payload FROM operations WHERE key=?", (order.key,)).fetchone()
            if old[0] != payload:
                raise HTTPException(409, "Содержание операции изменено")
        return {"accepted": True, "mode": "MOCK"}

    @app.get("/v1/inventory")
    def inventory():
        # This API is isolated on the internal Compose network, one bank per stand.
        with closing(sqlite3.connect(path)) as db:
            return {"mode": "MOCK", "keys": [r[0] for r in db.execute("SELECT key FROM operations")]}

    @app.post("/v1/status")
    def status(lookup: Lookup):
        with closing(sqlite3.connect(path)) as db:
            record = db.execute("SELECT payload,received,reference FROM operations WHERE key=?",
                                (lookup.key,)).fetchone()
        if not record:
            raise HTTPException(404, "Операция не поступала")
        raw, received, ref = record
        order = Order.model_validate_json(raw)
        due = received + (30 if order.scenario == "delayed" else 2)
        result = "Отказ" if order.scenario == "declined" else "Проведено"
        schedule = [(due, result, ref)]
        if order.scenario == "duplicate":
            schedule.append((due + 1, result, ref))
        if order.scenario == "returned":
            schedule.append((due + 4, "Возврат", ref + "-R"))
        at = clock()
        events = [
            {"reference": reference, "result": state,
             "effective": datetime.fromtimestamp(when, UTC).date().isoformat()}
            for when, state, reference in schedule if when <= at
        ]
        return {"mode": "MOCK", "order": order.model_dump(), "events": events,
                "complete": len(events) == len(schedule)}

    return app


app = create(Path(os.environ.get("BANK_HOME", "var/bank-mock")))
