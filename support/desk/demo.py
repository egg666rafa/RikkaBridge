"""Synthetic scenarios with real state transitions. No event is attributed to an actual customer."""

from uuid import uuid4

from . import contracts as c
from . import workflow as w
from .database import connect, schema
from .jobs import work_once

SPACE = "demo"
STAFF = "演示支持"
REVIEWER = "演示审核"
ENGINEER = "演示研发"
GUIDE_TITLE = "旧对话看不到新增的 MCP 工具"
GUIDE_CONTENT = "请保留原会话，新建对话并选回同一助手，检查工具列表。若新对话可见、原会话不可见，请记录两处列表差异和应用版本，不要删除历史记录。"


def submit(db, topic, body, reporter, version="", device="", priority="normal", analyze=False):
    payload = c.Create(
        request_id=uuid4(),
        topic=topic,
        body=body,
        reporter=reporter,
        product_version=version,
        device=device,
        priority=priority,
    )
    return w.create(db, SPACE, payload, analyze=analyze)["id"]


def act(db, n, action, message="", **kwargs):
    ticket = w.row(db, "tickets", SPACE, n)
    cmd = c.Action(
        request_id=uuid4(), revision=ticket["revision"], action=action, message=message, **kwargs
    )
    return w.staff(db, SPACE, n, cmd, STAFF)


def approved_guide(db):
    n = submit(
        db, GUIDE_TITLE, "在助手里添加了新服务，已有对话里还是旧列表。", "样例 01", "2.1.2", "Android 14"
    )
    act(db, n, "respond", GUIDE_CONTENT)
    w.customer(
        db,
        SPACE,
        n,
        c.Customer(request_id=uuid4(), revision=2, action="confirm", message="新对话里工具列表已出现。"),
    )
    cmd = c.Draft(
        request_id=uuid4(),
        revision=3,
        title=GUIDE_TITLE,
        content=GUIDE_CONTENT,
        applies=">=2.0,<3.0",
        area="MCP",
    )
    article = w.draft(db, SPACE, n, cmd, STAFF)
    w.review(
        db,
        SPACE,
        article["id"],
        c.Review(request_id=uuid4(), revision=1, action="publish", note="演练用排查步骤，保留原会话。"),
        REVIEWER,
    )
    return article["id"]


def seed(db):
    db.execute("SELECT pg_advisory_xact_lock(840501)")
    if db.execute("SELECT 1 FROM metadata WHERE key='demo-v1'").fetchone():
        return False
    approved_guide(db)
    repaired = submit(
        db,
        "切换到后台后语音播放中断",
        "锁屏后播报暂停，回到前台也无法继续。",
        "样例 02",
        "2.4.1",
        "Android 14",
    )
    defect = act(
        db,
        repaired,
        "escalate",
        "切后台、锁屏、回到前台，播放没有恢复。",
        title="语音播放状态在锁屏后未恢复",
        area="语音",
    )
    w.fix(
        db,
        SPACE,
        defect["defect_id"],
        c.Fix(
            request_id=uuid4(),
            revision=1,
            release="2.4.2-demo",
            outcome="请在测试包里锁屏再回到对话，确认播报能恢复。",
        ),
        ENGINEER,
    )
    n = submit(
        db,
        "工具执行成功，消息只显示第一跳",
        "服务端有成功日志，客户端没有显示后续消息。",
        "样例 03",
        "2.0.2",
        "Android 15",
    )
    act(
        db,
        n,
        "escalate",
        "同版本两次复现。请检查回传工具结果后的下一轮请求。",
        title="工具执行成功后客户端不显示后续结果",
        area="MCP",
    )
    n = submit(
        db,
        "DeepSeek 快速标题一直为空",
        "普通对话正常，设置了快速标题模型但没有标题。",
        "样例 04",
        "2.3.0",
    )
    act(db, n, "ask", "请补充设备系统与标题模型的完整名称，以及脱敏后的错误码。")
    submit(
        db,
        "MCP 服务在旧对话里不显示",
        "启用后，旧对话列表不显示工具，新对话正常。",
        "样例 05",
        "2.3.1",
        "Android 14",
        analyze=True,
    )
    submit(
        db,
        "检查更新失败，聊天正常",
        "点击检查更新提示失败，应用内消息收发正常。",
        "样例 06",
        "",
        "Android 13",
        "low",
        True,
    )
    submit(
        db,
        "开启内置搜索后 MCP 工具消失",
        "同一个 Gemini 模型，取消内置搜索即可看到工具。",
        "样例 07",
        "2.4.0",
        "Android 16",
        analyze=True,
    )
    submit(
        db,
        "MCP 工具执行成功但没有显示结果",
        "同一条请求服务端返回成功，聊天里只显示第一跳。",
        "样例 08",
        "2.0.2",
        "Android 15",
        "urgent",
        True,
    )
    submit(
        db,
        "SSE MCP 连接首次成功，第二次无法调用",
        "同一对话第一次能列出工具，再次调用就一直等待。新建会话后又只能成功一次。",
        "样例 09",
        "2.2.0",
        "Pixel 8 · Android 15",
        "urgent",
        True,
    )
    db.execute("INSERT INTO metadata VALUES ('demo-v1','ready')")
    return True


def run():
    with connect() as db:
        schema(db)
        created = seed(db)
    print("Created demo" if created else "Existing demo preserved")
    if created:
        while work_once(connect, only_demo=True):
            pass


if __name__ == "__main__":
    run()
