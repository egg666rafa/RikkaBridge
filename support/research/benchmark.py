"""Paired local load test. Real FastAPI routes, queue and PostgreSQL, no hosted inference."""

import math
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import UTC, datetime
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from desk import retrieval
from desk.api import create_app
from desk.database import LOCAL, connect
from desk.demo import approved_guide
from desk.diagnosis import digest
from research.collect import save
from research.isolated import isolated
from research.scenarios import CASES

CLIENTS = 8
COPIES = 2


def summary(rows):
    def percentiles(values):
        values = sorted(values)
        return {str(k): values[math.ceil(k / 100 * len(values)) - 1] for k in (50, 95)}

    return {
        "n": len(rows),
        "attempts": sum(row["attempts"] for row in rows),
        "ok": sum(row["status"] == "succeeded" for row in rows),
        **{k: percentiles(row[k] for row in rows) for k in ("work_ms", "queue_ms", "total_ms")},
    }


def trial(mode):
    with isolated(index=True):
        with connect() as db:
            approved_guide(db)
            size = db.execute("SELECT count(*) AS n FROM upstream").fetchone()["n"]
            assert size > 0
            retrieval.search(db, "MCP 工具第二次调用失败")
        jobs = [
            {
                "request_id": str(uuid4()),
                "topic": title,
                "body": body,
                "product_version": version,
                "device": device,
            }
            for _, title, body, version, device, *_ in CASES * COPIES
        ]
        with (
            patch.object(retrieval, "public_index", retrieval.build_lexical)
            if mode == "rebuild"
            else nullcontext(),
            TestClient(
                create_app(), base_url="http://127.0.0.1", headers={"X-Desk-Request": "1"}
            ) as api,
        ):

            def submit(payload):
                res = api.post("/api/demo/tickets", json=payload)
                res.raise_for_status()
                return res.json()

            with ThreadPoolExecutor(max_workers=CLIENTS) as threads:
                result = list(threads.map(submit, [x for body in jobs for x in (body, body)]))
            assert result[::2] == result[1::2]
            order = {r["id"]: i for i, r in enumerate(result[::2])}
            assert len(order) == len(jobs)
            end = time.monotonic() + 90
            with connect() as db:
                db.autocommit = True
                while db.execute(
                    "SELECT 1 FROM work WHERE status IN ('queued','running') LIMIT 1"
                ).fetchone():
                    if time.monotonic() > end:
                        raise TimeoutError("Queue did not drain within 90 seconds.")
                    time.sleep(0.1)
                rows = db.execute(
                    """SELECT ticket,status,attempts,duration_ms AS work_ms,
                       round(1000*EXTRACT(EPOCH FROM (started_at-created_at)))::int AS queue_ms,
                       round(1000*EXTRACT(EPOCH FROM (finished_at-created_at)))::int AS total_ms,
                       details->'proposal' AS proposal FROM work ORDER BY ticket"""
                ).fetchall()
                assert len(rows) == len(order)
                assert db.execute("SELECT count(*) AS n FROM operations").fetchone()["n"] == len(order)
            for row in rows:
                row["case"] = order[row.pop("ticket")]
                plan = row.pop("proposal")
                assert plan and row["attempts"] == 1 and row["status"] == "succeeded"
                row["result"] = digest(
                    {
                        k: plan[k]
                        for k in (
                            "area",
                            "action",
                            "message",
                            "routing",
                            "related",
                            "history",
                            "guides",
                            "defects",
                        )
                    }
                )
            rows.sort(key=lambda row: row["case"])
            print(mode, summary(rows), flush=True)
            return {"mode": mode, "titles": size, "posts": len(result), "rows": rows}


def check(report):
    assert report["cases_sha"] == digest(CASES)
    rounds = report["rounds"]
    assert [r["mode"] for r in rounds] == ["rebuild", "cached", "cached", "rebuild"]
    for batch in rounds:
        assert batch["posts"] == 2 * len(batch["rows"]) == 2 * COPIES * len(CASES)
        assert [r["case"] for r in batch["rows"]] == list(range(COPIES * len(CASES)))
        assert [r["result"] for r in batch["rows"]] == [r["result"] for r in rounds[0]["rows"]]
        assert all(r["status"] == "succeeded" and r["attempts"] == 1 for r in batch["rows"])
    for policy in ("rebuild", "cached"):
        assert (
            summary([r for batch in rounds if batch["mode"] == policy for r in batch["rows"]])
            == report["summary"][policy]
        )
    print("Paired load test", report["summary"])


def main():
    batches = [trial(x) for x in ("rebuild", "cached", "cached", "rebuild")]
    report = {
        "source": "synthetic-local-load",
        "at": datetime.now(UTC).isoformat(),
        "cases_sha": digest(CASES),
        "clients": CLIENTS,
        "workers": 1,
        "notes": "ASGI in-process, warmed BGE, PostgreSQL. Two identical requests per logical ticket. Nearest-rank percentiles.",
        "summary": {
            policy: summary([r for b in batches if b["mode"] == policy for r in b["rows"]])
            for policy in ("rebuild", "cached")
        },
        "rounds": batches,
    }
    check(report)
    save(LOCAL / "benchmark.json", report)


if __name__ == "__main__":
    main()
