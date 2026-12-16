"""Versioned, explicitly shared topics. PowerContext stores each revision in a separate scope per assistant."""

import argparse
import json
import subprocess
from hashlib import sha256
from pathlib import Path

import assistant_store
import context
from fastmcp import FastMCP

MARKER = "RikkaBridge shared v1"
PORT = 18085
WINDOW = 4


def dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


def field(value, maximum, label, minimum=1):
    value = assistant_store.clean(value)
    if not minimum <= len(value) <= maximum or len(value.splitlines()) != 1:
        raise ValueError(f"{label}须为 {minimum} 至 {maximum} 字的单行文字")
    return value


def entry(topic, version, stamp, body):
    return dict(topic=topic, version=version, stamp=stamp, **json.loads(body))


def current(item):
    return entry(item.topic, item.revision, item.stamp, item.body)


def can_undo_new(versions):
    # A flag or confirmation alone doesn't replace the original content.
    return (
        bool(versions)
        and versions[-1]["version"] == 1
        and all(v["action"] in ("flag", "keep") for v in versions[:-1])
    )


class Shared:
    def __init__(self, lab, assistant):
        self.lab = lab
        if assistant not in lab.assistants().values():
            raise ValueError("请先选择现有助手")
        with lab.lock:
            self.scope = lab.scopes(MARKER).get(assistant)
            if not self.scope:
                self.scope = lab.post(
                    "scopes", title=assistant, summary=MARKER, idempotency_key="shared-v1-" + assistant
                )["scope_id"]

    def result(self, entries, status="ok", **extra):
        return dict(status=status, scope=self.scope, entries=entries, **extra)

    def get(self, topic):
        return self.lab.heads(self.scope).get(assistant_store.key(field(topic, 64, "主题", 2)))

    def read(self, topic):
        item = self.get(topic)
        if not item:
            return self.result([], "missing", version=0)
        value = current(item)
        if value["action"] == "flag":
            return self.result(
                [], "disputed", version=item.revision, message="该条待核实，不作为确定事实。请用户检查。"
            )
        if value["value"] is None:
            return self.result([], "missing", version=item.revision)
        return self.result([value], version=item.revision)

    def versions(self, item):
        return [
            entry(v["topic"], v["revision"], v["stamp"], v["body"])
            for v in self.lab.history(item, limit=WINDOW)
        ]

    def details(self, item, **extra):
        versions = self.versions(item) if item else []
        return self.result(versions, undo_new=can_undo_new(versions), **extra)

    def history(self, topic="", offset=0):
        with self.lab.lock:
            if topic:
                return self.details(self.get(topic))
            if offset < 0:
                raise ValueError("无效的页码")
            values = sorted(self.lab.heads(self.scope).values(), key=lambda m: m.stamp, reverse=True)
            return self.result(
                [current(m) for m in values[offset : offset + 10]], more=len(values) > offset + 10
            )

    def update(self, source, topic, expected, action, *, value="", target=0):
        topic = field(topic, 64, "主题", 2)
        with self.lab.lock:
            item = self.get(topic)
            if (item.revision if item else 0) != expected:
                raise assistant_store.Conflict("版本已变化，未写入。请刷新核对，不能自动重试。")
            prior = current(item) if item else None
            data = {"source": source, "action": action, "value_source": source}
            if action == "change":
                value = field(value, 400, "内容")
                if prior and prior["action"] == "flag":
                    raise assistant_store.Conflict("存在待核实意见，请先由用户确认或回滚。")
                if prior and prior["value"] == value:
                    return self.result([prior], "unchanged", message="内容相同，没有新增版本。")
                data.update(value=value)
            elif not prior:
                raise ValueError("找不到该主题")
            elif action == "flag":
                if source != "Codex" or not prior["value"] or prior["action"] == "flag":
                    raise ValueError("只能对当前有效记录提出一次质疑")
                data.update(
                    reason=field(value, 180, "核对理由"),
                    value=prior["value"],
                    value_source=prior["value_source"],
                )
            elif action == "keep":
                if prior["action"] != "flag":
                    raise ValueError("没有待核实的变更")
                data.update(value=prior["value"], value_source=prior["value_source"])
            elif action == "restore":
                versions = self.versions(item)
                if target == 0 and can_undo_new(versions):
                    data.update(value=None, restored=0)
                else:
                    old = next((v for v in versions if v["version"] == target), None)
                    if (
                        not old
                        or target >= expected
                        or old["action"] == "flag"
                        or old["value"] == prior["value"]
                    ):
                        raise ValueError("请选择近期内容不同的历史版本")
                    data.update(value=old["value"], value_source=old["value_source"], restored=target)
            else:
                raise ValueError("未知操作")
            body = dump(data)
            saved = (
                self.lab.edit(item, body, "decision")
                if item
                else self.lab.add(self.scope, topic, body, "decision")
            )
            updated = current(saved)
            if action == "change":
                return self.result([updated] + ([prior] if prior else []), "changed")
            status = {"restore": "已回滚，历史仍保留。", "keep": "已确认保留。", "flag": "已标记待核实。"}
            return self.details(saved, message=status[action])


def pairing_home(home, store):
    path = Path(home) / "shared-pairing" / sha256(store.scope.encode()).hexdigest()
    path.mkdir(exist_ok=True, parents=True)
    return path


def make_app(home, store, *, client_approval=False):
    server = FastMCP("RikkaShared", mask_error_details=True)

    def respond(fn):
        try:
            return dump(fn())
        except ValueError as e:
            return dump(store.result([], "error", message=str(e)))

    def writable():
        if not client_approval:
            raise ValueError("共享记忆只读，未写入。")

    @server.tool
    def read_shared(topic: str) -> str:
        """需要跨应用确认某个主题时查询。只输入主题，不传对话。返回最新有效版本或待核实状态。"""
        return respond(lambda: store.read(topic))

    @server.tool
    def change_shared(topic: str, expected_version: int, value: str) -> str:
        """仅当用户明确要求共享长期结论时，先查 read_shared，用返回的版本号申请写入。新建用 0。
        闲聊、推测、临时意愿不写。写一条简短结论。被拒或版本冲突不得重试。以工具回执为准。"""

        def change():
            writable()
            return store.update("RikkaHub", topic, expected_version, "change", value=value)

        return respond(change)

    @server.tool
    def review_shared(
        topic: str = "",
        action: str = "history",
        expected_version: int = 0,
        target_version: int = 0,
        scope: str = "",
        offset: int = 0,
    ) -> str:
        """仅供用户在共享记忆面板核查历史、确认及回滚，不作为对话工具。"""

        def review():
            if scope and scope != store.scope:
                raise assistant_store.Conflict("连接对应的共享记忆库已变更。")
            if action == "history":
                return store.history(topic, offset)
            writable()
            if scope != store.scope or action not in ("keep", "restore"):
                raise ValueError("请在共享记忆面板重新选择操作")
            return store.update("RikkaHub", topic, expected_version, action, target=target_version)

        return respond(review)

    return context.protected_http(server, pairing_home(home, store))


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("assistant")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve").add_argument("--client-approval", action="store_true")
    commands.add_parser("init")
    commands.add_parser("pair")
    commands.add_parser("bind-codex")
    commands.add_parser("history").add_argument("topic", nargs="?", default="")
    commands.add_parser("read").add_argument("topic")
    for action in ("change", "flag", "restore", "keep"):
        cmd = commands.add_parser(action)
        cmd.add_argument("topic")
        cmd.add_argument("expected", type=int)
        if action in ("change", "flag"):
            cmd.add_argument("value")
        if action == "restore":
            cmd.add_argument("target", type=int)
    args = parser.parse_args()
    with assistant_store.open_lab(assistant_store.HOME) as lab:
        assistant = lab.assistants().get(args.assistant)
        if args.command == "init":
            if not assistant:
                assistant = lab.create(args.assistant)
            Shared(lab, assistant)
            print("共享助手已就绪。")
            return
        if not assistant:
            parser.error("未找到助手，请先执行 init。")
        if args.command == "bind-codex":
            scope = lab.scopes(MARKER).get(assistant)
            if not scope:
                parser.error("此助手尚无共享记忆库，请先完成 RikkaShared 配对。")
            (context.ROOT / "codex-shared-scope.txt").write_text(scope, encoding="utf-8")
            print("Codex 将只读取此助手的共享主题，不读取其个人记录。")
            return
        store = Shared(lab, assistant)
        if args.command == "pair":
            headers = {"Authorization": "Bearer " + context.token(pairing_home(assistant_store.HOME, store))}
            config = {"type": "streamable_http", "url": f"http://127.0.0.1:{PORT}/mcp", "headers": headers}
            subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-Command",
                    "Set-Clipboard -Value ([Console]::In.ReadToEnd())",
                ],
                input=json.dumps({"mcpServers": {"RikkaShared": config}}),
                text=True,
                check=True,
            )
            print("配对信息已复制，请私下导入后清空剪贴板。")
        elif args.command == "serve":
            import uvicorn

            print("RikkaShared", args.assistant, "信任客户端审批" if args.client_approval else "只读")
            uvicorn.run(
                make_app(assistant_store.HOME, store, client_approval=args.client_approval),
                host="127.0.0.1",
                port=PORT,
                access_log=False,
                proxy_headers=False,
            )
        elif args.command in ("history", "read"):
            print(dump(getattr(store, args.command)(args.topic)))
        else:
            try:
                print(
                    dump(
                        store.update(
                            "Codex",
                            args.topic,
                            args.expected,
                            args.command,
                            value=getattr(args, "value", ""),
                            target=getattr(args, "target", 0),
                        )
                    )
                )
            except ValueError as e:
                parser.error(str(e))


if __name__ == "__main__":
    main()
