"""Every staff/customer decision is checked and appended in the same PostgreSQL transaction."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version
from psycopg import sql

from .database import obj, scalar

OPEN = {"new", "active", "waiting"}
CATEGORIES = {"bug": "故障反馈", "enhancement": "功能建议"}


class Problem(Exception):
    def __init__(self, message, status=422):
        self.message, self.status = message, status
        super().__init__(message)


def require(condition, reason, status=422):
    if not condition:
        raise Problem(reason, status)


def once(db, actor, key, payload, operation):
    """Identical retries return the original receipt. Concurrent inserts serialize on the unique key."""
    data = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(data.encode()).hexdigest()
    inserted = db.execute(
        """INSERT INTO operations(actor,request_id,signature)
        VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING request_id""",
        (actor, key, digest),
    ).fetchone()
    if not inserted:
        previous = db.execute(
            "SELECT signature,result FROM operations WHERE actor=%s AND request_id=%s", (actor, key)
        ).fetchone()
        require(previous["signature"] == digest, "同一个请求编号已用于其他内容。", 409)
        return previous["result"]
    result = scalar(operation())
    db.execute(
        "UPDATE operations SET result=%s WHERE actor=%s AND request_id=%s", (obj(result), actor, key)
    )
    return result


def row(db, table, space, n, revision=None):
    query = sql.SQL("SELECT * FROM {} WHERE origin=%s AND id=%s").format(sql.Identifier(table))
    if revision is not None:
        query += sql.SQL(" FOR UPDATE")
    item = db.execute(query, (space, n)).fetchone()
    require(item, "记录不存在。", 404)
    if revision is not None:
        require(item["revision"] == revision, "记录已更新，请刷新后再操作。", 409)
    return item


def record(db, ticket, actor, action, message, **details):
    db.execute(
        """INSERT INTO history(ticket,revision,actor,action,message,details)
                  VALUES (%s,%s,%s,%s,%s,%s)""",
        (ticket["id"], ticket["revision"], actor, action, message, obj(details)),
    )
    return {
        "id": ticket["id"],
        "state": ticket["state"],
        "revision": ticket["revision"],
        "defect_id": ticket["defect_id"],
    }


def enqueue(db, ticket, engine="local", kind="diagnosis"):
    require(ticket["state"] in OPEN, "当前阶段无需诊断。", 409)
    if kind == "category":
        analysis = ticket["analysis"]
        vote = (analysis or {}).get("routing") or {}
        require(
            engine == "deepseek"
            and vote.get("count") == 3
            and len(vote["votes"]) == 5
            and not vote.get("review")
            and current_sources(db, ticket["origin"], analysis),
            "仅对当前五条近邻中三票同类、尚未复核的标题开放分类复核。",
            409,
        )
    job = db.execute(
        """INSERT INTO work(ticket,origin,revision,engine,kind) VALUES (%s,%s,%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING id,status""",
        (ticket["id"], ticket["origin"], ticket["revision"], engine, kind),
    ).fetchone()
    require(job, "本单已有诊断在执行。", 409)
    return job


def create(db, space, item, actor="客户", analyze=True):
    ticket = db.execute(
        """INSERT INTO tickets(origin,topic,body,product_version,device,reporter,priority)
        VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
        (space, item.topic, item.body, item.product_version, item.device, item.reporter, item.priority),
    ).fetchone()
    receipt = record(db, ticket, actor, "submit", item.body)
    if analyze:
        receipt["job"] = enqueue(db, ticket)
    return receipt


def change(db, t, actor, action, message, updates, **details):
    # New evidence invalidates in-flight work. A finished proposal is kept only in its immutable run.
    if action not in ("claim", "note", "classify"):
        db.execute(
            """UPDATE work SET status='stale',finished_at=now() WHERE ticket=%s
                      AND status IN ('queued','running')""",
            (t["id"],),
        )
    updates["revision"] = t["revision"] + 1
    updates["updated_at"] = datetime.now(UTC)
    if action not in ("claim", "note", "draft", "classify"):
        updates["analysis"] = None
    fields = sql.SQL(",").join(sql.SQL("{}=%s").format(sql.Identifier(key)) for key in updates)
    updated = db.execute(
        sql.SQL("UPDATE tickets SET {} WHERE id=%s RETURNING *").format(fields),
        (*updates.values(), t["id"]),
    ).fetchone()
    return record(db, updated, actor, action, message, **details)


def current_sources(db, space, analysis, lock=False):
    if not analysis:
        return False
    for cite in sorted(analysis.get("guides", []), key=lambda g: g["id"]):
        if lock:
            db.execute(
                "SELECT id FROM knowledge WHERE origin=%s AND id=%s FOR SHARE", (space, cite["id"])
            )
        valid = db.execute(
            """SELECT 1 FROM articles WHERE id=%s AND origin=%s AND seq=%s AND status='published'""",
            (cite["id"], space, cite["seq"]),
        ).fetchone()
        if not valid:
            return False
    return True


def staff(db, space, n, cmd, actor):
    action = cmd.action
    # When linking, lock the defect before its tickets, just like fix(). No lost subscribers.
    if action == "link":
        require(cmd.defect_id, "请选择要关联的研发单。")
        target = db.execute(
            "SELECT * FROM defects WHERE origin=%s AND id=%s FOR UPDATE", (space, cmd.defect_id)
        ).fetchone()
        require(target and target["phase"] == "open", "研发单不存在或已修复。", 409)
    t = row(db, "tickets", space, n, cmd.revision)
    message = cmd.message
    state = t["state"]
    extra = {}
    proposal = t["analysis"]
    if cmd.run_id:
        require(
            current_sources(db, space, proposal, lock=True) and proposal["run_id"] == cmd.run_id,
            "建议或引用的知识已更新，请重新诊断。",
            409,
        )
        extra["run_id"] = cmd.run_id
    if action == "classify":
        require(cmd.category, "请选择工单类型。")
        old = t["category"]
        require(cmd.category != old, "当前工单已是该分类。", 409)
        # Count only recommendations actually displayed when the operator decided.
        vote = (proposal.get("routing") or {}) if cmd.run_id else {}
        review = vote.get("review") or {}
        require(cmd.review_id == review.get("run_id"), "分类参考已变化，请核对后重选。", 409)
        label = CATEGORIES[cmd.category]
        return change(
            db,
            t,
            actor,
            action,
            f"由{CATEGORIES[old]}改为{label}" if old else f"确认为{label}",
            {"category": cmd.category},
            previous=old,
            category=cmd.category,
            local_label=vote.get("label"),
            model_label=review.get("label"),
            diagnosis_id=cmd.run_id,
            review_id=cmd.review_id,
        )
    if (
        proposal
        and action in {"ask", "respond", "escalate", "link"}
        and current_sources(db, space, proposal)
    ):
        extra["suggested_run"] = proposal["run_id"]
        if action != proposal["action"]:
            extra["decision"] = "different"
        elif cmd.run_id:
            extra["decision"] = "as_written" if message == proposal["message"] else "edited"
        else:
            extra["decision"] = "manual"
    if action == "claim":
        require(state in OPEN and not t["assignee"], "该单已接手或已流转。", 409)
        return change(
            db,
            t,
            actor,
            action,
            "已接手工单",
            {"assignee": actor, "state": "active" if state == "new" else state},
        )
    if action == "note":
        require(message, "请输入内部备注。")
        return change(db, t, actor, action, message, {})
    if action == "unlink":
        require(state == "engineering", "工单尚未关联正在处理的研发单。", 409)
        require(message, "请填写取消原因。")
        receipt = change(
            db,
            t,
            actor,
            action,
            message,
            {"state": "active", "defect_id": None},
            defect_id=t["defect_id"],
        )
        enqueue(db, row(db, "tickets", space, n))
        return receipt
    require(state in OPEN, "当前状态不支持此操作。", 409)
    require(message, "请补全处理内容。")
    updates = {"assignee": t["assignee"] or actor}
    if action == "ask":
        updates.update(state="waiting")
    elif action == "respond":
        updates.update(state="verify", resolution=message)
    else:
        if action == "escalate":
            require(cmd.title, "请填写研发单标题。")
            target = db.execute(
                """INSERT INTO defects(origin,title,details,area)
                VALUES (%s,%s,%s,%s) RETURNING id""",
                (space, cmd.title, message, cmd.area),
            ).fetchone()
        else:
            require(action == "link", "未知的处理动作。")
        updates.update(state="engineering", defect_id=target["id"])
        extra["defect_id"] = target["id"]
    return change(db, t, actor, action, message, updates, **extra)


def fix(db, space, n, cmd, actor):
    defect = row(db, "defects", space, n, cmd.revision)
    require(defect["phase"] == "open", "此研发单已经修复。", 409)
    db.execute(
        """UPDATE defects SET phase='fixed',release=%s,outcome=%s,revision=revision+1,
                  updated_at=now() WHERE id=%s""",
        (cmd.release, cmd.outcome, n),
    )
    tickets = db.execute(
        """SELECT * FROM tickets WHERE origin=%s AND defect_id=%s AND state='engineering'
                          ORDER BY id FOR UPDATE""",
        (space, n),
    ).fetchall()
    followups = []
    for t in tickets:
        message = f"请在版本 {cmd.release} 验证。{cmd.outcome}"
        followups.append(
            change(
                db,
                t,
                actor,
                "fix",
                message,
                {"state": "verify", "resolution": message},
                defect_id=n,
                release=cmd.release,
            )
        )
    return {"id": n, "followups": followups}


def customer(db, space, n, cmd):
    t = row(db, "tickets", space, n, cmd.revision)
    action, state = cmd.action, t["state"]
    allowed = {
        "supplement": OPEN | {"engineering"},
        "confirm": {"verify"},
        "reject": {"verify"},
        "reopen": {"closed"},
    }
    require(state in allowed[action], "处理进度有变化，请刷新反馈页面。", 409)
    if action == "confirm":
        return change(db, t, "客户", action, cmd.message or "已确认解决", {"state": "closed"})
    require(cmd.message, "请补充现象或复现步骤。")
    updates = {
        "device": cmd.device or t["device"],
        "product_version": cmd.product_version or t["product_version"],
    }
    if state != "engineering":
        updates.update(state="active", resolution="", defect_id=None)
    if action == "reopen":
        # A reopened source no longer supports its recommendations.
        rows = db.execute(
            "SELECT id FROM knowledge WHERE origin=%s AND ticket=%s ORDER BY id FOR UPDATE", (space, n)
        ).fetchall()
        for k in rows:
            source = row(db, "articles", space, k["id"])
            if source["status"] != "disputed":
                append_revision(db, source, "disputed", "系统", "来源工单已重开，请复核。")
    receipt = change(db, t, "客户", action, cmd.message, updates, previous_defect=t["defect_id"])
    if receipt["state"] == "active":
        receipt["job"] = enqueue(db, row(db, "tickets", space, n))
    return receipt


def validate_version(value):
    try:
        SpecifierSet(value)
    except InvalidSpecifier:
        raise Problem("版本范围示例为 >=2.0,<3，留空表示不限版本。") from None


def applies(spec, version):
    if not spec:
        return True
    try:
        return Version(version) in SpecifierSet(spec)
    except InvalidVersion:
        return False


def append_revision(db, src, status, actor, note):
    return db.execute(
        """INSERT INTO revisions(article,seq,title,content,status,applies,actor,note)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING article AS id,seq,status""",
        (src["id"], src["seq"] + 1, src["title"], src["content"], status, src["applies"], actor, note),
    ).fetchone()


def draft(db, space, n, cmd, actor):
    t = row(db, "tickets", space, n, cmd.revision)
    require(t["state"] == "closed", "需客户确认解决后才可沉淀知识。", 409)
    validate_version(cmd.applies)
    article = db.execute(
        "INSERT INTO knowledge(origin,ticket,area) VALUES (%s,%s,%s) RETURNING id", (space, n, cmd.area)
    ).fetchone()
    result = append_revision(
        db,
        {
            "id": article["id"],
            "seq": 0,
            "title": cmd.title,
            "content": cmd.content,
            "applies": cmd.applies,
        },
        "draft",
        actor,
        "从已确认的处理记录提取",
    )
    change(db, t, actor, "draft", cmd.title, {}, article_id=article["id"])
    return result


def review(db, space, n, cmd, actor):
    locked = db.execute(
        "SELECT id FROM knowledge WHERE origin=%s AND id=%s FOR UPDATE", (space, n)
    ).fetchone()
    require(locked, "知识不存在。", 404)
    art = row(db, "articles", space, n)
    require(art["seq"] == cmd.revision, "知识版本已更新，请刷新后再操作。", 409)
    match cmd.action:
        case "publish":
            require(art["status"] == "draft", "只能发布待审草稿。", 409)
            status = "published"
        case "dispute":
            require(art["status"] != "disputed", "已经暂停引用。", 409)
            status = "disputed"
        case "revise":
            require(cmd.title and cmd.content, "请填写标题和处理方法。")
            validate_version(cmd.applies)
            art.update(title=cmd.title, content=cmd.content, applies=cmd.applies)
            status = "draft"
        case "restore":
            old = db.execute(
                """SELECT title,content,applies FROM revisions
                              WHERE article=%s AND seq=%s AND status='published' AND seq<%s""",
                (n, cmd.target, art["seq"]),
            ).fetchone()
            require(old, "只能恢复之前已发布的版本。")
            art.update(old)
            status = "published"
    if status == "published" and art["ticket"]:
        require(
            row(db, "tickets", space, art["ticket"])["state"] == "closed", "来源工单已重新打开。", 409
        )
    reason = f"恢复 v{cmd.target} · {cmd.note}" if cmd.action == "restore" else cmd.note
    return append_revision(db, art, status, actor, reason)
