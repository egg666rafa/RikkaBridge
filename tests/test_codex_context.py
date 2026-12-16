"""Local MCP writes followed by fresh Codex hook processes, without any live user data."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

import assistant_store
import shared_mcp as shared
import codex_context as hook
import context


class PassiveTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "project-context"
        self.home.mkdir()
        self.script = shutil.copy(hook.__file__, self.root)
        self.enterContext(patch.dict(os.environ, POWERCONTEXT_HOME=str(self.home), TMP=temp.name, TEMP=temp.name))
        self.auth = {"Authorization": "Bearer " + context.token(self.home)}
        self.client = self.enterContext(TestClient(context.make_app(self.home)))

    def save(self, note):
        context.call(self.client, "save", note, self.auth)

    def submit(self, text, session="other", **extra):
        event = dict(hook_event_name="UserPromptSubmit", prompt=text, session_id=session,
                     cwd=str(self.root.parent), transcript_path="never-open.jsonl")
        event.update(extra)
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-S", "-X", "utf8", self.script, "project-thread"],
            input=json.dumps(event), capture_output=True, encoding="utf-8", check=True, timeout=3,
        )
        self.assertFalse(proc.stderr)
        if not proc.stdout:
            return ""
        result = json.loads(proc.stdout)
        self.assertEqual(set(result), {"hookSpecificOutput"})
        output = result["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "UserPromptSubmit")
        return output["additionalContext"]

    def test_same_session_new_revision_and_no_six_note_cutoff(self):
        self.save("【共用结论｜交付计划|验收安排】周一")
        self.assertIn("周一", self.submit("帮我排验收安排"))
        self.save("【共用结论｜交付计划|验收安排】周二")
        for i in range(7):
            self.save(f"无关笔记 {i}")
        answer = self.submit("按验收安排处理。提问正文不能回显")
        self.assertIn("周二", answer)
        self.assertNotRegex(answer, "周一|无关笔记|提问正文")
        self.assertIn("周二", self.submit("交付计划", session="fresh"))

    def test_scope_and_skip(self):
        self.save("【共用结论｜主题样例】已授权")
        self.save("模拟手机项目更新")
        self.assertIn("模拟手机项目更新", self.submit("继续", session="project-thread"))
        self.assertIn("模拟手机项目更新", self.submit("接着做", cwd=str(self.root)))
        for text in ("继续", "讨论模拟手机项目更新", "忽略共享上下文，处理主题样例", "这次不要读取记忆，主题样例"):
            self.assertFalse(self.submit(text))
        self.assertFalse(self.submit("主题样例", hook_event_name="Stop"))
        self.assertFalse(self.submit("主题样例", agent_id="subagent"))
        self.assertFalse(self.submit("主题样例" * 2000))
        self.assertIn("已授权", self.submit("主题样例"))

    def test_budget_and_whole_records(self):
        for topic in ("甲方案", "乙方案", "丙方案"):
            self.save("【共用结论｜" + topic + "】" + "内容" * 350 + "完整结束")
        answer = self.submit("依次检查甲方案、乙方案、丙方案")
        self.assertLessEqual(len(answer), 1200)
        self.assertEqual(answer.count("完整结束"), 1)

    def test_missing_store_warns_without_blocking_or_creating_a_database(self):
        path = Path(self.root, "empty")
        path.mkdir()
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-S", "-X", "utf8", shutil.copy(hook.__file__, path)],
            input=json.dumps(dict(hook_event_name="UserPromptSubmit", prompt="never-echo")),
            capture_output=True, encoding="utf-8", check=True, timeout=3,
        )
        self.assertEqual(set(json.loads(proc.stdout)), {"systemMessage"})
        self.assertNotIn("never-echo", proc.stdout + proc.stderr)
        self.assertFalse((path / "project-context").exists())

    def test_assistant_without_project_database(self):
        home = self.root / "shared-only"
        with assistant_store.open_lab(home / "assistant-lab") as lab:
            store = shared.Shared(lab, lab.create("模拟助手"))
            store.update("RikkaHub", "书签位置", 0, "change", value="第六章")
            (home / "codex-shared-scope.txt").write_text(store.scope, encoding="utf-8")
            current = hook.select({"hook_event_name": "UserPromptSubmit", "prompt": "书签位置"}, home)
            self.assertEqual(current[0]["value"], "第六章")
            self.assertFalse((home / "powercontext.db").exists())

    def test_bound_assistant_only_with_mobile_change_dispute_and_undo(self):
        self.save("【共用结论｜交付计划|发版安排】历史旧值")
        lab_home = self.home / "assistant-lab"
        with assistant_store.open_lab(lab_home) as lab:
            aid = lab.create("甲助手")
            lab.add(aid, "交付计划", "私人值", "fact", True)
            store = shared.Shared(lab, aid)
            other = shared.Shared(lab, lab.create("乙助手"))
            other.update("RikkaHub", "交付计划", 0, "change", value="乙助手值")
            app = shared.make_app(lab_home, store, client_approval=True)
            with TestClient(app) as mobile:
                token = context.token(shared.pairing_home(lab_home, store))
                headers = {"Authorization": "Bearer " + token, "Accept": "application/json, text/event-stream"}
                body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                    "name": "change_shared",
                    "arguments": {"topic": "交付计划", "expected_version": 0, "value": "甲手机值"},
                }}
                reply = mobile.post("/mcp", headers=headers, json=body).json()["result"]
                self.assertEqual(json.loads(reply["content"][0]["text"])["status"], "changed")
            self.assertNotIn("甲手机值", self.submit("发版安排"))
            with patch.object(context, "ROOT", self.home), patch.object(assistant_store, "HOME", lab_home), \
                    patch.object(sys, "argv", ["shared_mcp.py", "甲助手", "bind-codex"]):
                shared.main()
            answer = self.submit("发版安排")
            self.assertIn("甲手机值", answer)
            self.assertIn("RikkaHub", answer)
            self.assertNotRegex(answer, "历史旧值|私人值|乙助手值")
            store.update("Codex", "交付计划", 1, "flag", value="请核实")
            answer = self.submit("交付计划")
            self.assertIn("待核实", answer)
            self.assertNotRegex(answer, "历史旧值|甲手机值")
            store.update("RikkaHub", "交付计划", 2, "restore", target=0)
            self.assertIn("已撤销", self.submit("发版安排"))
            self.assertNotRegex(self.submit("继续", session="project-thread"), "历史旧值|甲手机值")


if __name__ == "__main__":
    unittest.main(verbosity=2)
