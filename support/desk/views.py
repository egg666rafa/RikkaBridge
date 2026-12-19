"""Read models. Portal responses are built from allow-listed fields and public events."""

from . import workflow as w


def queue(db, space):
    return db.execute(
        """SELECT t.id,t.topic,t.body,t.product_version,t.device,t.reporter,t.priority,
        t.state,t.category,t.assignee,t.defect_id,t.created_at,t.updated_at,t.revision,t.analysis->>'area' AS area,
        j.status AS run_state FROM tickets t
        LEFT JOIN LATERAL (SELECT status FROM work WHERE ticket=t.id ORDER BY id DESC LIMIT 1) j ON true
        WHERE t.origin=%s ORDER BY t.updated_at DESC,t.id DESC""",
        (space,),
    ).fetchall()


def detail(db, space, n):
    t = w.row(db, "tickets", space, n)
    t["history"] = db.execute(
        """SELECT revision,action,message,details,actor,created_at
        FROM history WHERE ticket=%s ORDER BY revision""",
        (n,),
    ).fetchall()
    t["runs"] = db.execute(
        """SELECT id,engine,kind,status,revision,created_at,finished_at,duration_ms,fault,
        details-'proposal' AS details FROM work WHERE ticket=%s ORDER BY id DESC LIMIT 8""",
        (n,),
    ).fetchall()
    t["obsolete"] = bool(t["analysis"]) and not w.current_sources(db, space, t["analysis"])
    if t["obsolete"]:
        t["analysis"] = None
    return t


def portal(db, space, n):
    item = db.execute(
        """SELECT id,topic,product_version,device,revision,state,created_at FROM tickets
        WHERE id=%s AND origin=%s""",
        (n, space),
    ).fetchone()
    w.require(item, "反馈记录不存在。", 404)
    item["history"] = db.execute(
        """SELECT action,message,created_at FROM history WHERE ticket=%s
        AND action IN ('submit','supplement','ask','respond','fix','confirm','reject','reopen')
        ORDER BY revision""",
        (n,),
    ).fetchall()
    return item


def defects(db, space):
    defects = db.execute(
        """SELECT d.*,coalesce(jsonb_agg(jsonb_build_object(
        'id',t.id,'topic',t.topic,'state',t.state) ORDER BY t.id) FILTER (WHERE t.id IS NOT NULL),'[]') AS tickets
        FROM defects d LEFT JOIN tickets t ON t.defect_id=d.id AND t.origin=d.origin
        WHERE d.origin=%s GROUP BY d.id ORDER BY d.phase DESC,d.updated_at DESC,d.id DESC""",
        (space,),
    ).fetchall()
    # A failed verification detaches the live ticket. Keep its outcome with the original release.
    by_id = {d["id"]: d for d in defects}
    for d in defects:
        d["returns"] = []
    for item in db.execute(
        """SELECT t.id,t.topic,h.action,h.message,h.created_at,
                  (h.details->>'previous_defect')::int AS defect
        FROM history h JOIN tickets t ON t.id=h.ticket
        WHERE t.origin=%s AND h.action IN ('reject','reopen')
          AND h.details->>'previous_defect' IS NOT NULL ORDER BY h.id DESC""",
        (space,),
    ).fetchall():
        by_id[item["defect"]]["returns"].append(item)
    return defects


def articles(db, space):
    return db.execute(
        """SELECT a.*, (SELECT jsonb_agg(to_jsonb(r) ORDER BY seq DESC)
        FROM revisions r WHERE r.article=a.id) AS versions
        FROM articles a WHERE origin=%s ORDER BY created_at DESC,id DESC""",
        (space,),
    ).fetchall()


def metrics(db, space):
    numbers = db.execute(
        """SELECT count(*) AS total,
        count(*) FILTER (WHERE state='closed') AS closed,
        count(*) FILTER (WHERE state='verify') AS waiting,
        count(*) FILTER (WHERE state='engineering') AS engineering
        FROM tickets WHERE origin=%s""",
        (space,),
    ).fetchone()
    actions = db.execute(
        """SELECT count(*) FILTER (WHERE action IN ('reject','reopen')) AS returned,
        count(*) FILTER (WHERE h.details->>'decision'='as_written') AS as_written,
        count(*) FILTER (WHERE h.details->>'decision'='edited') AS edited,
        count(*) FILTER (WHERE h.details->>'decision'='different') AS different,
        count(*) FILTER (WHERE h.details ? 'run_id') AS referenced,
        count(*) FILTER (WHERE action='classify') AS decisions,
        count(*) FILTER (WHERE action='classify' AND h.details->>'previous' IS NOT NULL) AS reclassified,
        count(h.details->>'local_label') AS local_votes,
        count(*) FILTER (WHERE h.details->>'local_label'=h.details->>'category') AS local_agreed,
        count(h.details->>'model_label') AS model_votes,
        count(*) FILTER (WHERE h.details->>'model_label'=h.details->>'category') AS model_agreed,
        count(*) FILTER (WHERE action='fix') AS callbacks
        FROM history h JOIN tickets t ON t.id=h.ticket WHERE t.origin=%s""",
        (space,),
    ).fetchone()
    runs = db.execute(
        """SELECT engine,kind,count(*) AS total,count(*) FILTER (WHERE status='succeeded') AS ok,
        count(*) FILTER (WHERE status='failed') AS failed,count(*) FILTER (WHERE status='stale') AS stale,
        percentile_disc(0.5) WITHIN GROUP (ORDER BY duration_ms) FILTER (WHERE status='succeeded') AS median_ms,
        percentile_disc(0.95) WITHIN GROUP (ORDER BY duration_ms) FILTER (WHERE status='succeeded') AS p95_ms,
        sum(coalesce((details->>'peak_cny')::numeric,0)) AS peak_cny
        FROM work WHERE origin=%s GROUP BY engine,kind ORDER BY engine,kind""",
        (space,),
    ).fetchall()
    times = db.execute(
        """WITH first_contact AS (
        SELECT t.id, EXTRACT(EPOCH FROM (min(h.created_at) - t.created_at)) AS seconds
          FROM tickets t JOIN history h ON t.id=h.ticket
         WHERE t.origin=%s AND h.action IN ('ask','respond','fix') GROUP BY t.id)
        SELECT count(*) AS contacts, percentile_disc(0.5) WITHIN GROUP (ORDER BY seconds) AS first_reply
          FROM first_contact""",
        (space,),
    ).fetchone()
    return {**numbers, **actions, **times, "runs": runs}
