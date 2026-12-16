"""Replay a mobile edit, dispute and rollback against a temporary PowerContext database."""
from pathlib import Path
from tempfile import TemporaryDirectory

from assistant_store import Conflict, open_lab
from codex_context import select
from shared_mcp import Shared


def demo(home):
    topic = "交付计划"
    with open_lab(home / "assistant-lab") as lab:
        shared = Shared(lab, lab.create("示例助手"))
        (home / "codex-shared-scope.txt").write_text(shared.scope, encoding="utf-8")

        def show():
            event = {"hook_event_name": "UserPromptSubmit", "prompt": "根据交付计划安排测试"}
            record, = select(event, home)
            content = record.get("status") or record["value"]
            print(f'v{record["version"]}  {record["source"]:<10}  {content}')
            return record

        shared.update("Codex", topic, 0, "change", value="先测模拟器")
        show()
        shared.update("RikkaHub", topic, 1, "change", value="明天直接上真机")
        show()
        shared.update("Codex", topic, 2, "flag", value="这是临时安排吗？")
        if "value" in show():
            raise RuntimeError("Disputed content reached the prompt")
        try:
            shared.update("RikkaHub", topic, 2, "restore", target=1)
        except Conflict:
            print("    已拒绝旧页面提交的 v2 回滚请求")
        else:
            raise RuntimeError("Expected a stale-version conflict")
        shared.update("RikkaHub", topic, 3, "restore", target=1)
        restored = show()
        if (restored["version"], restored["value_source"], restored["value"]) != (4, "Codex", "先测模拟器"):
            raise RuntimeError("Restored value or attribution differs")
        print("    v4 保留内容来源 Codex，操作来源 RikkaHub")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        demo(Path(tmp))
