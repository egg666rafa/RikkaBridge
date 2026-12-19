"""A separate, read-only MCP endpoint using the existing RikkaBridge HTTP pairing boundary."""

from __future__ import annotations

import argparse
import importlib.util
import json
from typing import Annotated

from fastmcp import FastMCP
from pydantic import Field

from .database import LOCAL, ROOT, connect
from .retrieval import search
from .workflow import applies

HOME = LOCAL / "mcp"
PORT = 18941
URL = f"http://127.0.0.1:{PORT}/mcp"
SPEC = importlib.util.spec_from_file_location("rikka_context", ROOT.parent / "context.py")
context = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(context)


def app(home=HOME):
    home.mkdir(parents=True, exist_ok=True)
    server = FastMCP("RikkaSupport")
    read = {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}

    @server.tool(annotations=read)
    def search_public_issues(query: Annotated[str, Field(min_length=1, max_length=180)]) -> dict:
        """按故障现象检索 RikkaHub 公开标题。只返回排查线索，不代表已经修复。"""
        with connect() as db:
            return {"source": "rikkahub/rikkahub", "items": search(db, query)}

    @server.tool(annotations=read)
    def read_demo_guide(area: str, version: str) -> dict:
        """仅查询模拟区已发布且适用于指定应用版本的排查步骤，不读取个人工单。"""
        with connect() as db:
            rows = db.execute(
                """SELECT id,seq,title,content,applies FROM articles
                WHERE origin='demo' AND area=%s AND status='published' ORDER BY id DESC""",
                (area,),
            ).fetchall()
        return {"source": "synthetic", "items": [r for r in rows if applies(r["applies"], version)][:5]}

    return context.protected_http(server, home)


def pairing(home=HOME):
    home.mkdir(parents=True, exist_ok=True)
    return {
        "mcpServers": {
            "RikkaSupport": {
                "type": "streamable_http",
                "url": URL,
                "headers": {"Authorization": "Bearer " + context.token(home)},
            }
        }
    }


def check():
    import httpx

    with httpx.Client(base_url=URL.removesuffix("/mcp"), timeout=15, trust_env=False) as client:
        assert client.post("/mcp").status_code == 401
        headers = pairing()["mcpServers"]["RikkaSupport"]["headers"]
        headers["Accept"] = "application/json, text/event-stream"

        def rpc(method, **params):
            response = client.post(
                "/mcp",
                headers=headers,
                json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            )
            response.raise_for_status()
            result = response.json()["result"]
            assert not result.get("isError")
            return result

        tools = rpc("tools/list")["tools"]
        assert {t["name"] for t in tools} == {"search_public_issues", "read_demo_guide"}
        assert all(t["annotations"]["readOnlyHint"] for t in tools)
        result = rpc(
            "tools/call",
            name="search_public_issues",
            arguments={"query": "SSE MCP 连接首次成功，第二次无法调用"},
        )
        items = result["structuredContent"]["items"]
        assert any(item["id"] == 730 for item in items)
        result = rpc("tools/call", name="read_demo_guide", arguments={"area": "MCP", "version": "2.2.1"})
        assert result["structuredContent"]["source"] == "synthetic"
        print(
            "MCP OK · unauthenticated 401 · 2 read-only tools · top issue",
            items[0]["id"],
            "· demo guides",
            len(result["structuredContent"]["items"]),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["serve", "pair", "check"])
    args = parser.parse_args()
    if args.action == "serve":
        import uvicorn

        uvicorn.run(app(), host="127.0.0.1", port=PORT, access_log=False, proxy_headers=False)
    elif args.action == "pair":
        (LOCAL / "mcp_pair.json").write_text(json.dumps(pairing(), indent=2), encoding="utf-8")
        print("Saved in .local/mcp_pair.json. Keep the private pairing file local.")
    else:
        check()
