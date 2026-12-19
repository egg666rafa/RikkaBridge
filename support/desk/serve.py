"""Start both local endpoints under one console. Ctrl+C shuts down the listeners together."""

from __future__ import annotations

import argparse
import threading
import time
import webbrowser

import uvicorn

from .access import open_staff
from .api import app
from .bridge import PORT
from .bridge import app as mcp_app

WEB = 18940


def open_local(role):
    if role == "demo":
        webbrowser.open(f"http://127.0.0.1:{WEB}/")
    else:
        open_staff(role, WEB)


def server(application, port):
    return uvicorn.Server(
        uvicorn.Config(
            application,
            host="127.0.0.1",
            port=port,
            access_log=False,
            proxy_headers=False,
            timeout_graceful_shutdown=4,
        )
    )


def run(role=None):
    web = server(app, WEB)
    mcp = server(mcp_app(), PORT)
    secondary = threading.Thread(target=mcp.run, name="support-mcp", daemon=True)
    secondary.start()
    while not mcp.started:
        if not secondary.is_alive():
            raise RuntimeError("RikkaSupport MCP could not start on 18941.")
        time.sleep(0.05)

    def launch():
        while not web.started:
            if web.should_exit:
                return
            time.sleep(0.05)
        open_local(role)

    if role:
        threading.Thread(target=launch, daemon=True).start()
    try:
        web.run()
    finally:
        mcp.should_exit = True
        secondary.join(timeout=6)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", choices=["demo", "owner", "support", "engineer", "reviewer"])
    args = parser.parse_args()
    run(args.open)
