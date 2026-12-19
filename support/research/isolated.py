"""A disposable PostgreSQL database for integration checks and repeatable demo scenarios."""

import os
from contextlib import contextmanager
from uuid import uuid4

from psycopg import sql

from desk import database


@contextmanager
def isolated(index=False):
    previous = os.environ.get("DESK_DB")
    name = "support_test_" + uuid4().hex
    with database.connect() as admin:
        admin.autocommit = True
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        os.environ["DESK_DB"] = name
        try:
            with database.connect() as db:
                database.schema(db)
                if index:
                    with (
                        admin.cursor().copy("COPY upstream TO STDOUT (FORMAT BINARY)") as source,
                        db.cursor().copy("COPY upstream FROM STDIN (FORMAT BINARY)") as sink,
                    ):
                        for block in source:
                            sink.write(block)
                    row = admin.execute("SELECT value FROM metadata WHERE key='index'").fetchone()
                    if row:
                        db.execute("INSERT INTO metadata VALUES ('index', %s)", (row["value"],))
            yield name
        finally:
            if previous is None:
                del os.environ["DESK_DB"]
            else:
                os.environ["DESK_DB"] = previous
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
