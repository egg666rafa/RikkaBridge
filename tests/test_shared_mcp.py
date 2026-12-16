"""Disposable PowerContext, with the same MCP methods invoked by the Android client."""

import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import assistant_store
import shared_mcp as shared
from starlette.testclient import TestClient


class SharedTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.home = Path(stack.enter_context(TemporaryDirectory(dir=Path(__file__).parent)))
        self.lab = stack.enter_context(assistant_store.open_lab(self.home))
        self.store = shared.Shared(self.lab, self.lab.create("模拟助手"))
        self.client = stack.enter_context(
            TestClient(shared.make_app(self.home, self.store, client_approval=True))
        )
        self.headers = {
            "Authorization": "Bearer " + shared.context.token(shared.pairing_home(self.home, self.store)),
            "Accept": "application/json, text/event-stream",
        }

    def rpc(self, tool, **params):
        res = self.client.post(
            "/mcp",
            headers=self.headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": tool, "arguments": params},
            },
        )
        res.raise_for_status()
        reply = res.json()["result"]
        self.assertFalse(reply.get("isError"), reply)
        return json.loads(reply["content"][0]["text"])

    def change(self, version, value):
        return self.rpc("change_shared", topic="交付计划", expected_version=version, value=value)

    def review(self, action, version, target=0):
        return self.rpc(
            "review_shared",
            scope=self.store.scope,
            topic="交付计划",
            action=action,
            expected_version=version,
            target_version=target,
        )

    def test_versions_sources_and_stale_rollback(self):
        self.store.update("Codex", "交付计划", 0, "change", value="稳定后测试")
        receipt = self.change(1, "明天开始测试")
        self.assertEqual(receipt["status"], "changed")
        newest, old = receipt["entries"]
        self.assertEqual((newest["source"], old["source"]), ("RikkaHub", "Codex"))
        self.assertEqual(self.change(1, "明天开始测试")["status"], "error")
        self.assertEqual(self.change(2, "明天开始测试")["status"], "unchanged")
        self.assertEqual(self.review("restore", 1, 1)["status"], "error")
        restored = self.review("restore", 2, 1)["entries"]
        self.assertEqual([e["version"] for e in restored], [3, 2, 1])
        self.assertEqual(
            (restored[0]["source"], restored[0]["value_source"], restored[0]["restored"]),
            ("RikkaHub", "Codex", 1),
        )
        self.assertEqual(self.review("restore", 2, 1)["status"], "error")
        with assistant_store.open_lab(self.home) as again:
            second = shared.Shared(again, again.assistants()["模拟助手"])
            self.assertEqual(second.read("交付计划")["entries"], restored[:1])

    def test_flag_user_confirmation_and_no_silent_overwrite(self):
        self.change(0, "今晚测试")
        self.store.update("Codex", "交付计划", 1, "flag", value="可能只限今天")
        self.assertEqual(self.store.read("交付计划")["status"], "disputed")
        self.assertEqual(self.store.read("交付计划")["entries"], [])
        self.assertEqual(self.change(2, "后天测试")["status"], "error")
        flagged = self.store.history("交付计划")["entries"][0]
        self.assertEqual((flagged["value_source"], flagged["reason"]), ("RikkaHub", "可能只限今天"))
        self.assertEqual(self.review("keep", 2)["entries"][0]["action"], "keep")
        self.assertEqual(self.store.read("交付计划")["entries"][0]["value"], "今晚测试")

    def test_undo_new_and_keep_history(self):
        self.change(0, "今晚测试")
        self.assertTrue(self.store.history("交付计划")["undo_new"])
        self.review("restore", 1, 0)
        self.assertEqual(self.store.read("交付计划")["status"], "missing")
        self.assertEqual(self.change(0, "今晚测试")["status"], "error")
        self.assertEqual(self.review("restore", 2, 1)["entries"][0]["value"], "今晚测试")
        self.change(3, "明天测试")
        self.change(4, "后天测试")
        self.assertEqual([r["version"] for r in self.store.history("交付计划")["entries"]], [5, 4, 3, 2])
        self.assertEqual(len(self.lab.history(self.store.get("交付计划"))), 5)
        self.assertEqual(self.review("restore", 5, 1)["status"], "error")
        self.assertEqual(self.review("restore", 5, 2)["entries"][0]["value"], None)

    def test_undo_new_after_flag_but_not_after_replacement(self):
        self.change(0, "今晚测试")
        flagged = self.store.update("Codex", "交付计划", 1, "flag", value="临时计划？")
        self.assertTrue(flagged["undo_new"])
        self.assertIsNone(self.review("restore", 2, 0)["entries"][0]["value"])
        self.change(3, "明天测试")
        self.assertFalse(self.store.history("交付计划")["undo_new"])
        self.assertEqual(self.review("restore", 4, 0)["status"], "error")
        self.assertIsNone(self.review("restore", 4, 3)["entries"][0]["value"])

    def test_two_clients_cannot_both_overwrite(self):
        self.change(0, "今晚测试")

        def edit(client):
            try:
                return self.store.update(client, "交付计划", 1, "change", value=client)["status"]
            except assistant_store.Conflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(pool.map(edit, ["Codex", "RikkaHub"]), ["changed", "conflict"])

    def test_scope_and_readonly(self):
        self.assertEqual(self.client.post("/mcp").status_code, 401)
        self.change(0, "今晚测试")
        other = shared.Shared(self.lab, self.lab.create("第二助手"))
        self.assertFalse(other.history()["entries"])
        self.assertEqual(self.rpc("review_shared", scope=other.scope, topic="交付计划")["status"], "error")
        with TestClient(shared.make_app(self.home, other)) as client:
            self.assertEqual(client.post("/mcp", headers=self.headers).status_code, 401)
        with TestClient(shared.make_app(self.home, self.store)) as client:
            self.client = client
            self.assertEqual(self.change(1, "明天")["status"], "error")
            self.assertEqual(self.review("restore", 1, 0)["status"], "error")
            self.assertEqual(self.rpc("read_shared", topic="交付计划")["version"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
