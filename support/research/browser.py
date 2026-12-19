"""Run the installed Chrome against a throwaway database and a real HTTP listener."""

import argparse
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
import uvicorn

from desk import access, model
from desk.api import create_app
from desk.database import LOCAL, ROOT, connect
from desk.demo import run as seed_demo
from research.isolated import isolated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live-title", action="store_true", help="One paid request for a fixed synthetic title"
    )
    live = parser.parse_args().live_title
    expected = "历史对话中工具列表没刷新"
    sent = []

    def response(request):
        body = json.loads(request.content)
        assert body["messages"] == [
            {"role": "system", "content": model.CATEGORY},
            {"role": "user", "content": expected},
        ]
        assert not sent and "tools" not in body
        sent.append(expected)
        if live:
            with model.official() as api:
                return api.post("/chat/completions", json=body, timeout=25)
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": "bug"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                "model": "fixture",
            },
        )

    def classifier():
        return httpx.Client(base_url=model.HOST, transport=httpx.MockTransport(response))

    with (
        isolated(index=True),
        TemporaryDirectory(dir=LOCAL) as tmp,
        patch.object(access, "LOCAL", Path(tmp)),
        patch("desk.jobs.official", classifier),
        patch.object(model, "CONFIG", model.CONFIG if live else ROOT / "pyproject.toml"),
        socket.socket() as sock,
    ):
        access.secret.cache_clear()
        seed_demo()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        config = uvicorn.Config(
            create_app(), host="127.0.0.1", port=port, log_level="warning", access_log=False
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            deadline = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("Test server did not start.")
                time.sleep(0.05)
            subprocess.run(
                ["node", "tests/smoke.mjs"],
                cwd=ROOT / "web",
                check=True,
                timeout=160,
                env=dict(
                    os.environ,
                    DESK_BROWSER_FIXTURE=f"http://127.0.0.1:{port}",
                    DESK_FIXTURE_ROLES=json.dumps(
                        {r: access.staff_token(r) for r in ("support", "engineer", "reviewer")}
                    ),
                ),
            )
            assert sent == [expected]
            with connect() as db:
                rows = db.execute("SELECT * FROM work WHERE kind='category'").fetchall()
                assert len(rows) == 1 and rows[0]["status"] == "succeeded"
                usage = rows[0]["details"]["usage"]
                assert len(usage) == 1
                if live:
                    assert usage[0]["model"] == model.MODEL
                choice = db.execute(
                    """SELECT h.details FROM history h JOIN tickets t ON t.id=h.ticket
                       WHERE t.origin='personal' AND h.action='classify'"""
                ).fetchone()["details"]
                assert choice["category"] == "bug" and choice["review_id"] == rows[0]["id"]
                assert choice["model_label"] == rows[0]["details"]["review"]["label"]
                assert choice["local_label"] == "enhancement"
                name = LOCAL / "browser" / "acceptance.json"
                report = json.loads(name.read_text(encoding="utf-8"))
                report["title_review"] = {
                    "source": "synthetic",
                    "provider": "official" if live else "fixture",
                    "title": expected,
                    "sent_fields": ["normalized_masked_title"],
                    "details": rows[0]["details"],
                    "simulated_operator": choice,
                }
                name.write_text(
                    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
        finally:
            server.should_exit = True
            thread.join(timeout=12)
            access.secret.cache_clear()


if __name__ == "__main__":
    main()
