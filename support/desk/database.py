from __future__ import annotations

import json
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"


def config():
    password = os.environ.get("DESK_PASSWORD")
    if not password:
        password = (LOCAL / "db.env").read_text(encoding="utf-8-sig").strip().split("=", 1)[1]
    return {
        "host": os.getenv("DESK_HOST", "127.0.0.1"),
        "port": int(os.getenv("DESK_PORT", "55439")),
        "dbname": os.getenv("DESK_DB", "support"),
        "user": "desk",
        "password": password,
        "row_factory": dict_row,
        "connect_timeout": 5,
        "options": "-c timezone=UTC",
    }


def connect():
    return psycopg.connect(**config())


def pool():
    return ConnectionPool(kwargs=config(), min_size=1, max_size=10, timeout=6, open=False)


def schema(db):
    db.execute((ROOT / "desk" / "schema.sql").read_text("utf-8"))


def scalar(data):
    from datetime import datetime
    from uuid import UUID

    def encode(value):
        if isinstance(value, (datetime, UUID)):
            return str(value)
        raise TypeError(type(value).__name__)

    return json.loads(json.dumps(data, ensure_ascii=False, default=encode))


def obj(data):
    return Jsonb(scalar(data))
