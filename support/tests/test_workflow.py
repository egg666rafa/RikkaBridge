from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from desk import contracts as c
from desk import views
from desk import workflow as w
from desk.database import connect


def report(db, space="demo"):
    return w.create(
        db,
        space,
        c.Create(request_id=uuid4(), topic="MCP 首次可用", body="第二次没有返回"),
        analyze=False,
    )["id"]


def staff(db, n, rev, action, **kwargs):
    return w.staff(
        db, "demo", n, c.Action(request_id=uuid4(), revision=rev, action=action, **kwargs), "技术支持"
    )


def feedback(db, n, rev, action, message=""):
    return w.customer(
        db, "demo", n, c.Customer(request_id=uuid4(), revision=rev, action=action, message=message)
    )


def test_independent_verification(db):
    first, second, other = report(db), report(db), report(db, "personal")
    d = staff(db, first, 1, "escalate", title="连接未复用", message="已复现", area="MCP")["defect_id"]
    staff(db, second, 1, "link", defect_id=d, message="同版本同日志")
    with pytest.raises(w.Problem, match="不存在"):
        staff(db, other, 1, "link", defect_id=d, message="不同空间")
    result = w.fix(
        db, "demo", d, c.Fix(request_id=uuid4(), revision=1, release="2.1", outcome="请再试两次"), "研发"
    )
    assert [r["state"] for r in result["followups"]] == ["verify", "verify"]
    assert feedback(db, first, 3, "confirm")["state"] == "closed"
    assert feedback(db, second, 3, "reject", "仍然失败")["state"] == "active"
    assert w.row(db, "tickets", "demo", first)["state"] == "closed"
    assert w.row(db, "tickets", "demo", second)["defect_id"] is None
    result = views.defects(db, "demo")[0]
    assert result["tickets"][0]["id"] == first
    assert result["returns"][0]["id"] == second and result["returns"][0]["message"] == "仍然失败"
    assert w.row(db, "tickets", "personal", other)["revision"] == 1
    assert db.execute("SELECT count(*) AS n FROM history WHERE ticket=%s", (first,)).fetchone()["n"] == 4
    with pytest.raises(w.Problem, match="已修复"):
        staff(db, second, 4, "link", defect_id=d, message="不能再关联")


def test_missing_details_and_unlink(db):
    n = report(db)
    with pytest.raises(w.Problem):
        feedback(db, n, 1, "confirm")
    assert staff(db, n, 1, "ask", message="版本是多少？")["state"] == "waiting"
    assert feedback(db, n, 2, "supplement", "3.0")["state"] == "active"
    staff(db, n, 3, "escalate", title="标题", message="证据")
    assert feedback(db, n, 4, "supplement", "补充说明")["state"] == "engineering"
    assert staff(db, n, 5, "unlink", message="同症状，根因不同")["state"] == "active"


def test_approved_version_and_source_reopening(db):
    n = report(db)
    draft = c.Draft(
        request_id=uuid4(), revision=1, area="MCP", title="复查", content="再试两次", applies=">=2,<3"
    )
    with pytest.raises(w.Problem):
        w.draft(db, "demo", n, draft, "支持")
    staff(db, n, 1, "respond", message="更新后验证")
    feedback(db, n, 2, "confirm")
    draft.revision = 3
    k = w.draft(db, "demo", n, draft, "支持")["id"]

    def decide(rev, kind, **kwargs):
        return w.review(
            db,
            "demo",
            k,
            c.Review(request_id=uuid4(), revision=rev, action=kind, note="核对步骤", **kwargs),
            "审核",
        )

    assert decide(1, "publish")["seq"] == 2
    assert w.applies(">=2,<3", "2.5") and not w.applies(">=2,<3", "3.5") and not w.applies(">=2", "")
    assert decide(2, "dispute")["status"] == "disputed"
    with pytest.raises(w.Problem):
        decide(3, "restore", target=1)
    assert decide(3, "restore", target=2)["seq"] == 4
    assert feedback(db, n, 4, "reopen", "同一问题复发")["state"] == "active"
    assert w.row(db, "articles", "demo", k)["status"] == "disputed"
    with pytest.raises(w.Problem, match="重新打开"):
        decide(5, "restore", target=2)


def test_concurrent_idempotency_and_edit(db):
    request = uuid4()

    def same(_):
        with connect() as conn:
            return w.once(conn, "支持", request, {"path": "submit"}, lambda: {"id": report(conn)})

    with ThreadPoolExecutor(max_workers=4) as workers:
        receipts = list(workers.map(same, range(4)))
    n = receipts[0]["id"]
    assert len({r["id"] for r in receipts}) == 1
    assert db.execute("SELECT count(*) AS n FROM tickets").fetchone()["n"] == 1
    with pytest.raises(w.Problem, match="其他内容"):
        w.once(db, "支持", request, {"path": "other"}, lambda: None)

    def compete(i):
        try:
            with connect() as conn:
                return staff(conn, n, 1, "respond", message=str(i))["state"]
        except w.Problem as exc:
            return exc.status

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(compete, [1, 2]))
    assert set(results) == {"verify", 409}
