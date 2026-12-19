from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from desk.access import staff_token
from desk.api import create_app


@pytest.fixture
def client():
    with TestClient(
        create_app(background=False), base_url="http://127.0.0.1", headers={"X-Desk-Request": "1"}
    ) as c:
        yield c


def auth(role):
    return {"Authorization": "Bearer " + staff_token(role)}


def post(c, route, role="", status=200, **values):
    token = (
        auth(role)
        if role in ("support", "engineer", "owner", "reviewer")
        else ({"Authorization": "Bearer " + role} if role else {})
    )
    response = c.post("/api/" + route, headers=token, json={"request_id": str(uuid4()), **values})
    assert response.status_code == status, response.text[:170]
    return response.json()


def test_portal_no_internal_note_or_foreign_receipt(client):
    a = post(client, "personal/portal", topic="手机断流", body="第二次没有响应")
    b = post(client, "personal/portal", topic="检查更新", body="点击后无结果")
    base = "personal/portal/" + str(a["id"])
    task = "personal/tickets/" + str(a["id"]) + "/act"
    post(client, task, "support", revision=1, action="note", message="研发内部记录")
    post(client, task, "support", revision=2, action="ask", message="应用版本？")
    receipt = {"Authorization": "Bearer " + a["receipt"]}
    for role in ("support", "owner", "engineer", "reviewer"):
        assert (
            "receipt"
            not in client.get("/api/personal/tickets/" + str(a["id"]), headers=auth(role)).json()
        )
    record = client.get("/api/" + base, headers=receipt).json()
    assert "研发内部记录" not in str(record)
    assert "应用版本？" in str(record)
    assert set(record) == {
        "id",
        "topic",
        "product_version",
        "device",
        "revision",
        "state",
        "created_at",
        "history",
    }
    assert client.get("/api/personal/portal/" + str(b["id"]), headers=receipt).status_code == 403
    assert client.get("/api/personal/workspace", headers=receipt).status_code == 401
    post(client, base, b["receipt"], 403, revision=3, action="supplement", message="另一个客户")
    post(client, base, a["receipt"], 409, revision=1, action="supplement", message="过期")
    post(
        client,
        base,
        a["receipt"],
        revision=3,
        action="supplement",
        message="Android",
        device="Android",
        product_version="2.0",
    )
    assert client.get("/api/" + base, headers=receipt).json()["state"] == "active"


def test_role_and_origin_boundaries(client):
    assert client.get("/api/personal/workspace").status_code == 401
    assert client.get("/api/demo/workspace").status_code == 200
    assert client.get("/api/health", headers={"Host": "public.example"}).status_code == 400
    assert client.post("/api/demo/portal", headers={"X-Desk-Request": ""}, json={}).status_code == 403
    post(client, "personal/tickets", "engineer", 403, topic="故障", body="语音")
    t = post(client, "personal/tickets", "support", topic="故障", body="语音")
    assert client.get("/api/demo/workspace").json()["tickets"] == []
    assert client.get("/api/demo/tickets/" + str(t["id"])).status_code == 404
    route = "personal/tickets/" + str(t["id"]) + "/act"
    post(client, route, "reviewer", 403, revision=1, action="claim")
    d = post(client, route, "support", revision=1, action="escalate", title="播报", message="内部排查")
    fix = "personal/defects/" + str(d["defect_id"]) + "/fix"
    post(client, fix, "support", 403, revision=1, release="2.2", outcome="重试")
    result = post(client, fix, "engineer", revision=1, release="2.2", outcome="重试")
    assert result["followups"][0]["state"] == "verify"
    assert (
        "receipt"
        not in client.get("/api/personal/tickets/" + str(t["id"]), headers=auth("engineer")).json()
    )


def test_idempotency_queue_and_explicit_model_consent(client):
    key = str(uuid4())
    first = post(client, "demo/tickets", topic="旧会话", body="新增 MCP", request_id=key)
    assert first == post(client, "demo/tickets", topic="旧会话", body="新增 MCP", request_id=key)
    post(client, "demo/tickets", status=409, topic="另一单", body="新增 MCP", request_id=key)
    route = "demo/tickets/" + str(first["id"]) + "/analyze"
    post(client, route, status=403, revision=1, engine="deepseek", allow_external=True)
    post(client, route, "owner", 403, revision=1, engine="deepseek")
    post(client, route, status=409, revision=1, engine="local")
    assert client.get("/api/demo/workspace").json()["metrics"]["total"] == 1
    post(client, "demo/tickets", status=422, topic=" ", body="错误工单")


def test_staff_classification_is_audited_without_changing_the_proposal(client, monkeypatch):
    from desk import diagnosis, jobs
    from desk.database import connect

    vote = {"label": "bug", "count": 3, "votes": [{"id": i} for i in range(5)]}
    monkeypatch.setattr(diagnosis, "route", lambda db, topic: vote)
    new = post(client, "personal/portal", topic="工具响应异常", body="第二次调用失败")
    path = f"personal/tickets/{new['id']}"
    route = path + "/act"
    values = {"action": "classify", "revision": 1, "category": "bug"}
    post(client, route, "engineer", 403, **values)
    post(client, route, "support", **values)
    assert jobs.work_once(connect)
    proposal = client.get("/api/" + path, headers=auth("support")).json()["analysis"]
    edit = {
        "action": "classify",
        "revision": 2,
        "category": "enhancement",
        "request_id": str(uuid4()),
        "run_id": proposal["run_id"],
    }
    post(client, route, "support", 409, review_id=999, **edit)
    assert post(client, route, "support", **edit) == post(client, route, "support", **edit)
    item = client.get("/api/" + path, headers=auth("support")).json()
    assert item["category"] == "enhancement" and item["analysis"] == proposal
    assert item["state"] == "new" and item["revision"] == 3
    log = item["history"][-1]["details"]
    assert log["previous"] == log["local_label"] == "bug"
    assert log["diagnosis_id"] == proposal["run_id"] and log["model_label"] is None
    m = client.get("/api/personal/workspace", headers=auth("support")).json()["metrics"]
    assert (m["decisions"], m["reclassified"], m["local_votes"], m["local_agreed"]) == (2, 1, 1, 0)
    assert m["referenced"] == m["model_votes"] == 0
    receipt = {"Authorization": "Bearer " + new["receipt"]}
    customer = client.get(f"/api/personal/portal/{new['id']}", headers=receipt).json()
    assert "category" not in customer and len(customer["history"]) == 1
