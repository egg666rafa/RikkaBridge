"""Exercise the real queue and operator-only API on one fixed, synthetic multi-symptom report."""

import json
import time
from datetime import UTC, datetime
from uuid import uuid4

from fastapi.testclient import TestClient

from desk import demo
from desk.access import staff_token
from desk.api import create_app
from desk.database import LOCAL, connect
from desk.diagnosis import digest
from desk.model import MODEL, SYSTEM, TOOLS
from research.isolated import isolated
from research.scenarios import CASES


def run():
    kind, title, body, version, device, expected, area = next(c for c in CASES if c[0] == "multiple")
    with isolated(index=True):
        with connect() as db:
            demo.approved_guide(db)
            ticket = demo.submit(db, title, body, "模拟", version, device)
        with TestClient(
            create_app(),
            base_url="http://127.0.0.1",
            headers={"X-Desk-Request": "1", "Authorization": "Bearer " + staff_token("owner")},
        ) as client:
            base = f"/api/demo/tickets/{ticket}"
            req = {
                "request_id": str(uuid4()),
                "revision": 1,
                "engine": "deepseek",
                "allow_external": True,
            }
            receipt = client.post(base + "/analyze", json=req)
            receipt.raise_for_status()
            assert client.post(base + "/analyze", json=req).json() == receipt.json()
            deadline = time.monotonic() + 155
            while time.monotonic() < deadline:
                item = client.get(base).json()
                run = item["runs"][0]
                if run["status"] not in ("queued", "running"):
                    break
                time.sleep(0.35)
            assert len(item["runs"]) == 1 and item["state"] == "new" and len(item["history"]) == 1
            result = item["analysis"] or {}
            evidence = {
                "at": datetime.now(UTC).isoformat(),
                "scenario": kind,
                "source": "synthetic",
                "input_sha": digest([title, body, version, device]),
                "prompt_sha": digest([MODEL, SYSTEM, TOOLS]),
                "expected": expected,
                "expected_area": area,
                "action": result.get("action"),
                "area": result.get("area"),
                "run": run,
                "same_request_submissions": 2,
                "executions": 1,
                "state": item["state"],
                "history": len(item["history"]),
            }
            (LOCAL / "live-check.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
            )
            print(
                "API job",
                run["status"],
                result.get("action"),
                run["duration_ms"],
                run["details"].get("peak_cny"),
            )
            assert run["status"] == "succeeded" and result["action"] == expected


if __name__ == "__main__":
    run()
