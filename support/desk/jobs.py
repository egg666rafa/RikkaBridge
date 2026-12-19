"""Short PostgreSQL transactions around long model work. Never hold a ticket lock across inference."""

from __future__ import annotations

import logging
from threading import Event, Thread
from time import perf_counter

import httpx
from psycopg import Error as PgError
from psycopg_pool import PoolTimeout

from .database import obj
from .diagnosis import Investigation, digest, local, snapshot
from .embedding import normalize
from .model import ModelError, classify, deepseek, official, peak_cny
from .workflow import current_sources

log = logging.getLogger(__name__)


class Superseded(Exception):
    pass


def claim(db, only_demo=False, engine=None):
    return db.execute(
        """UPDATE work SET status='running',started_at=now(),attempts=attempts+1
        WHERE id=(SELECT id FROM work WHERE status='queued' AND (NOT %s OR (origin='demo' AND engine='local'))
        AND engine=coalesce(%s,engine)
        ORDER BY id FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING *""",
        (only_demo, engine),
    ).fetchone()


def recover(db):
    # Don't silently bill again after losing the response to an external request.
    db.execute("""UPDATE work SET status='failed',finished_at=now(),fault='任务执行中断，请人工重试。'
                  WHERE status='running' AND started_at < now()-interval '3 minutes'""")


def audit(session):
    return {"trace": session.trace, "usage": session.usage, "peak_cny": peak_cny(session.usage)}


def work_once(connection, only_demo=False, engine=None):
    with connection() as db:
        job = claim(db, only_demo, engine)
        if not job:
            return False
        t = db.execute("SELECT * FROM tickets WHERE id=%s", (job["ticket"],)).fetchone()
        case = snapshot(db, t)
        review = job["kind"] == "category"
    start = perf_counter()

    def progress(session):
        with connection() as db:
            updated = db.execute(
                """UPDATE work SET details=%s WHERE id=%s AND status='running'""",
                (obj(audit(session)), job["id"]),
            )
            if not updated.rowcount:
                raise Superseded

    session = Investigation(case, t["origin"], connection, progress)
    result = None
    fault = None
    try:
        if review:
            with official() as client:
                result = {"label": classify(client, case["topic"], session.usage)}
        else:
            result = (local if job["engine"] == "local" else deepseek)(session)
        result.update(run_id=job["id"], engine=job["engine"])
    except Superseded:
        if session.usage:
            with connection() as db:
                db.execute(
                    "UPDATE work SET details=%s WHERE id=%s AND status='stale'",
                    (obj(audit(session)), job["id"]),
                )
        return True
    except ModelError as exc:
        fault = str(exc)
    except httpx.TransportError:
        fault = "官方模型网络中断或超时，请检查后重试。"
    except Exception as exc:  # noqa: BLE001 -- record the failed job and keep the worker alive
        # Persist a visible failure without logging customer fields, keys or raw model output.
        fault = f"诊断未完成（{type(exc).__name__}），请检查配置和依赖。"
        log.error("run %s failed: %s", job["id"], type(exc).__name__)
    duration = round(1000 * (perf_counter() - start))
    with connection() as db:
        latest = db.execute("SELECT * FROM tickets WHERE id=%s FOR UPDATE", (t["id"],)).fetchone()
        status = "failed" if fault else "succeeded"
        source = latest["analysis"] if review else result
        if snapshot(db, latest) != case or (result and not current_sources(db, t["origin"], source)):
            status = "stale"
        details = audit(session)
        if result and status == "succeeded":
            details["review" if review else "proposal"] = result
        updated = db.execute(
            """UPDATE work SET status=%s,details=%s,source_hash=%s,fault=%s,
                           duration_ms=%s,finished_at=now() WHERE id=%s AND status='running'""",
            (
                status,
                obj(details),
                digest(normalize(case["topic"]) if review else case),
                fault,
                duration,
                job["id"],
            ),
        )
        if not updated.rowcount and session.usage:
            db.execute(
                "UPDATE work SET details=%s WHERE id=%s AND status='stale'",
                (obj(audit(session)), job["id"]),
            )
        if updated.rowcount and status == "succeeded":
            if review:
                db.execute(
                    """UPDATE tickets SET analysis=jsonb_set(analysis,'{routing,review}',%s)
                       WHERE id=%s""",
                    (obj(result), t["id"]),
                )
            else:
                db.execute("UPDATE tickets SET analysis=%s WHERE id=%s", (obj(result), t["id"]))
    return True


class Worker:
    def __init__(self, connection, engine):
        self.connection = connection
        self.engine = engine
        self.stop = Event()
        self.thread = Thread(target=self.loop, name="diagnosis-" + engine, daemon=True)

    def loop(self):
        idle = 0
        while not self.stop.is_set():
            try:
                if self.engine == "local" and not idle % 60:
                    with self.connection() as db:
                        recover(db)
                if not work_once(self.connection, engine=self.engine):
                    self.stop.wait(0.65)
                idle += 1
            except (PgError, PoolTimeout) as exc:
                log.error("waiting for database: %s", type(exc).__name__)
                self.stop.wait(3)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(timeout=6)
