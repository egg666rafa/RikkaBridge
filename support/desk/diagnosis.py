"""Read-only investigation tools. Only the workflow service can act on a recommendation."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from time import perf_counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .contracts import Area
from .database import scalar
from .embedding import tokens
from .retrieval import Lexical, route, search
from .workflow import applies

SECRET = re.compile(
    r"(?i)(?:\b(?:bearer|basic)\s+\S+|\b(?:sk-|gh[pousr]_|github_pat_)[\w\-]+|"
    r"(?:api[_ -]?key|password|token|密钥|密码)\s*[:=：]\s*\S+|"
    r"https?://\S+|[\w.+-]+@[\w.-]+|\b\d{9,}\b|\b\d{1,3}(?:\.\d{1,3}){3}\b)"
)


def mask(text):
    return SECRET.sub("[已隐藏]", text)


@dataclass(frozen=True)
class Pattern:
    key: str
    area: Area
    name: str
    trigger: str
    checks: tuple[str, ...]


# Hypotheses guide investigation only. An issue title is never used as a solution.
PATTERNS = (
    Pattern(
        "reconnect",
        "MCP",
        "重复调用失败",
        r"第二次|首次.{0,10}(成功|正常|可用)|再次调用|只能.{0,3}一次|second call",
        ("在同一对话连续调用两次，分别记录返回状态。", "新建对话重复测试，核对连接方式和会话是否复用。"),
    ),
    Pattern(
        "display",
        "MCP",
        "执行结果未显示",
        r"(执行|调用|运行).{0,6}(成功|完成|了).{0,20}(没|无|只|不|第一)|第一跳|第一步|只显示",
        ("对照服务端执行时间与客户端消息时间。", "检查工具结果回传后是否发出下一轮模型请求。"),
    ),
    Pattern(
        "conflict",
        "MCP",
        "内置搜索与工具配置",
        r"内置搜索|原生搜索|自带搜索|google search|自带联网",
        ("保持模型和工具不变，仅切换内置搜索做一次对照。", "记录两次请求中可用工具列表的差异。"),
    ),
    Pattern(
        "old_thread",
        "MCP",
        "已有对话的工具列表",
        r"(旧|原来|历史|老).{0,4}(对话|会话)|新对话.{0,6}(正常|可以|可用)",
        ("在新旧对话使用同一助手和模型比较工具列表。", "核对原会话创建时间及工具启用时间。"),
    ),
    Pattern(
        "transport",
        "MCP",
        "连接中断",
        r"断开|重连|拔线|拔掉|USB|拒绝连接|连接超时|连不上|disconnected|connection refused",
        (
            "分别记录 USB 和移动网络下的连接状态。",
            "检查地址是否只指向手机本机，以及服务所在设备是否在线。",
        ),
    ),
    Pattern(
        "protocol",
        "模型接口",
        "工具回传格式",
        r"reasoning_content|工具.{0,12}400|400.{0,12}工具",
        ("对照模型要求与工具回传字段，检查思考内容是否完整回传。", "只提供脱敏错误码与字段名。"),
    ),
    Pattern(
        "auth",
        "模型接口",
        "模型鉴权或额度",
        r"\b(401|403|402)\b|额度|鉴权|余额|unauthorized",
        ("区分鉴权错误与可用额度，核对模型和服务商是否匹配。", "不要发送任何密钥或完整请求头。"),
    ),
    Pattern(
        "title",
        "模型接口",
        "快速标题生成",
        r"标题|生成题目",
        ("分别用标题模型和聊天模型发送一条短消息。", "记录两个模型的名称及返回码。"),
    ),
    Pattern(
        "updates",
        "更新",
        "检查更新",
        r"检查更新|下载更新|升级失败|更新失败|update failed",
        ("区分检查版本失败与安装失败。", "记录安装来源、应用版本和错误提示。"),
    ),
    Pattern(
        "voice",
        "语音",
        "语音会话",
        r"语音|录音|麦克风|TTS|ASR",
        ("分别检查录音权限、转写结果及语音播放阶段。", "用同一模型发送文字消息做对照。"),
    ),
    Pattern(
        "tool",
        "MCP",
        "工具不可用",
        r"MCP|工具|tool call|function.call|SSE",
        (
            "核对助手是否启用工具以及当前模型是否支持工具调用。",
            "区分看不到工具、未发起调用与执行后没有结果。",
        ),
    ),
    Pattern(
        "chat",
        "对话",
        "对话异常",
        r"对话|聊天|消息|回答|流式|卡住",
        ("新建空对话做对照，保留原会话。", "记录异常发生在发送、等待还是显示阶段。"),
    ),
)
OTHER = Pattern("unknown", "其他", "现象待确认", "", ("补充触发操作、实际现象与预期结果。",))


def signals(text):
    found = [p for p in PATTERNS if re.search(p.trigger, text, re.IGNORECASE)]
    if not re.search("工具|mcp|调用|sse|联网|搜索|usb|重连|拔线|拔掉", text, re.IGNORECASE):
        found = [p for p in found if p.area != "MCP"]
    specific = [p for p in found if p.key not in ("chat", "tool")]
    if specific:
        return specific[:3]
    return found[:1] or [OTHER]


def snapshot(db, t):
    extra = db.execute(
        """SELECT message FROM history WHERE ticket=%s AND action IN ('supplement','reopen','reject')
                        ORDER BY revision DESC LIMIT 4""",
        (t["id"],),
    ).fetchall()
    return {
        "topic": mask(t["topic"]),
        "body": mask(t["body"]),
        "device": mask(t["device"]),
        "product_version": mask(t["product_version"]),
        "updates": [mask(x["message"]) for x in reversed(extra)],
    }


def digest(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    area: Area
    action: Literal["ask", "respond", "escalate"]
    summary: str = Field(min_length=2, max_length=210)
    checks: list[str] = Field(min_length=1, max_length=5)
    message: str = Field(min_length=2, max_length=800)
    guide_id: int | None = None
    related: list[int] = Field(default_factory=list, max_length=5)


def inspect_case(case):
    text = "\n".join([case["topic"], case["body"], *case["updates"]])
    patterns = signals(text)
    required = [
        label
        for key, label in [("product_version", "应用版本"), ("device", "设备和系统")]
        if not case[key]
    ]
    if len(text.strip()) < 16 or patterns[0] == OTHER or patterns[0].key == "tool":
        required.append("触发步骤和完整报错（请先脱敏）")
    return {
        "area": patterns[0].area,
        "signals": [p.key for p in patterns],
        "issues": [p.name for p in patterns],
        "missing": required,
        "checks": [c for p in patterns for c in p.checks][:5],
    }


def matching_guides(db, space, case, area):
    rows = db.execute(
        """SELECT id,title,seq,content,applies,area,ticket FROM articles
                       WHERE origin=%s AND status='published' AND area=%s ORDER BY id""",
        (space, area),
    ).fetchall()
    text = " ".join((case["topic"], case["body"], *case["updates"]))
    query = set(tokens(text))
    kinds = set(inspect_case(case)["signals"]) - {"unknown", "chat", "tool"}
    result = []
    for r in rows:
        if not applies(r["applies"], case["product_version"]):
            continue
        matched = {p.key for p in signals(r["title"])} & kinds
        title_tokens = set(tokens(r["title"]))
        coverage = len(title_tokens & query) / max(len(title_tokens), 1)
        if matched or (coverage >= 0.65 and len(title_tokens & query) >= 3):
            result.append((bool(matched), coverage, r))
    return [r for _, _, r in sorted(result, key=lambda x: (x[0], x[1]), reverse=True)[:3]]


def open_defects(db, space, case, area):
    rows = db.execute(
        """SELECT id,title,area FROM defects WHERE origin=%s AND phase='open'
                       AND area=%s ORDER BY id""",
        (space, area),
    ).fetchall()
    text = " ".join([case["topic"], case["body"], *case["updates"]])
    signals_now = set(inspect_case(case)["signals"])
    query = set(tokens(text))

    def matches(row):
        known = {p.key for p in signals(row["title"])} - {"tool", "chat", "unknown"}
        overlap = set(tokens(row["title"])) & query
        return bool(known & signals_now) or sum(len(word) > 1 for word in overlap) >= 4

    index = Lexical([r for r in rows if matches(r)])
    eligible = index.rank(text, 3)
    by_id = {r["id"]: r for r in rows}
    return [by_id[i] for i in eligible]


class Investigation:
    def __init__(self, case, space, connection, progress=None):
        self.case = case
        self.space = space
        self.connection = connection
        self.progress = progress
        self.trace = []
        self.results = {}
        self.usage = []
        self.verified = inspect_case(case)
        self.routing = None

    def call(self, name, arguments):
        start = perf_counter()
        area = arguments.get("area", self.verified["area"])
        if name == "inspect_case":
            result = self.verified
            detail = " / ".join(result["issues"])
            with self.connection() as db:
                self.routing = route(db, self.case["topic"])
        else:
            with self.connection() as db:
                if name == "search_history":
                    query = mask(arguments["query"])[:150].strip()
                    if not query:
                        raise ValueError("empty search")
                    result = search(db, query)
                elif name == "lookup_guides":
                    result = matching_guides(db, self.space, self.case, area)
                elif name == "find_defects":
                    result = open_defects(db, self.space, self.case, area)
                else:
                    raise ValueError("unknown tool")
            detail = f"{len(result)} 条"
        if name in ("lookup_guides", "find_defects", "search_history"):
            # A second query for another symptom must not erase citations already shown to the model.
            previous = self.results.get(name, [])
            by_id = {r["id"]: r for r in previous + result}
            self.results[name] = list(by_id.values())
        else:
            self.results[name] = result
        self.trace.append(
            {
                "tool": name,
                "detail": detail,
                "ms": round((perf_counter() - start) * 1000),
                "scope": area if name in ("find_defects", "lookup_guides") else None,
                "ids": [x["id"] for x in result] if isinstance(result, list) else [],
            }
        )
        if self.progress:
            self.progress(self)
        return result

    def finish(self, plan: Proposal):
        if (
            not {"inspect_case", "lookup_guides", "search_history", "find_defects"}
            <= self.results.keys()
        ):
            raise ValueError("incomplete investigation")
        facts = self.results["inspect_case"]
        history = self.results["search_history"]
        guides = self.results["lookup_guides"]
        selected = next((r for r in guides if r["id"] == plan.guide_id and r["area"] == plan.area), None)
        if not set(plan.related) <= {r["id"] for r in history}:
            raise ValueError("unknown issue reference")
        if plan.guide_id is not None and not selected:
            raise ValueError("unknown knowledge reference")
        # The caller never obtains a write tool. Reviewed replies come from the cited revision only.
        gate = ""
        if facts["missing"] and plan.action != "ask":
            gate = "关键信息不全，转为追问。"
            plan.action = "ask"
            plan.message = ask(facts)
        elif plan.action == "respond":
            if not selected:
                raise ValueError("reply without reviewed knowledge")
            if len(facts["issues"]) > 1:
                raise ValueError("one guide does not cover multiple issues")
            plan.message = selected["content"]
        if plan.action != "respond":
            plan.guide_id = None
        return scalar(
            {
                **plan.model_dump(),
                "missing": facts["missing"],
                "issues": facts["issues"],
                "gate": gate,
                "guides": guides,
                "history": history,
                "defects": self.results["find_defects"],
                "trace": self.trace,
                "usage": self.usage,
                "routing": self.routing,
            }
        )


def ask(facts):
    return (
        "请补充" + "、".join(facts["missing"]) + "。" + facts["checks"][0] + " 请勿提供密钥或个人信息。"
    )


def local(session):
    facts = session.call("inspect_case", {})
    extra = session.case["updates"][-1][:45] if session.case["updates"] else ""
    history = session.call(
        "search_history",
        {"query": session.case["topic"] + " " + session.case["body"][:60] + " " + extra},
    )
    guides = session.call("lookup_guides", {"area": facts["area"]})
    session.call("find_defects", {"area": facts["area"]})
    title = "、".join(facts["issues"])
    chosen = None
    if facts["missing"]:
        action = "ask"
        message = ask(facts)
        summary = f"疑似涉及{title}。还缺少{'、'.join(facts['missing'])}，先补齐再判断。"
    elif guides and len(facts["issues"]) == 1:
        action = "respond"
        chosen = guides[0]["id"]
        message = guides[0]["content"][:800]
        summary = f"找到与{title}相关的已审核步骤。请核对适用条件，发给客户验证。"
    else:
        action = "escalate"
        summary = f"建议排查{title}。暂无覆盖全部现象的已审核方案，先复现再决定是否转研发。"
        header = f"待核实：{title}。环境：{session.case['device']}，版本 {session.case['product_version']}。\n"
        checks = "\n建议核对：" + " ".join(facts["checks"][:3])
        details = "客户描述：" + session.case["body"][:360]
        if session.case["updates"]:
            details += "\n最新补充：" + session.case["updates"][-1][:240]
        room = 800 - len(header) - len(checks)
        if len(details) > room:
            details = details[: room - 1] + "…"
        message = header + details + checks
    return session.finish(
        Proposal(
            area=facts["area"],
            action=action,
            summary=summary,
            checks=facts["checks"],
            message=message,
            guide_id=chosen,
            related=[r["id"] for r in history[:3]],
        )
    )
