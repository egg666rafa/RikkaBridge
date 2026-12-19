"""Freeze only timeline fields needed to reconstruct labels and titles at query time."""

import json
import time
from collections import Counter

from research.collect import LOCAL, MARKS, clean, page, save

snapshot = json.loads((LOCAL / "issues.json").read_text("utf-8"))
issues = {x["id"]: x for x in snapshot["issues"]}
events = {}
for p in range(1, 151):
    items = page(f"issues/events?per_page=100&page={p}")
    for e in items:
        i = e.get("issue", {}).get("number")
        kind = e["event"]
        if i not in issues or e["created_at"] >= snapshot["at"][:19] + "Z":
            continue
        data = {"issue": i, "at": e["created_at"], "kind": kind, "id": e["id"]}
        if kind in ("labeled", "unlabeled"):
            if e["label"]["name"] not in MARKS:
                continue
            data["label"] = e["label"]["name"]
            actor = e.get("actor") or {}
            author = e["issue"].get("user") or {}
            if actor.get("type") == "User" and actor.get("id") and author.get("id"):
                data["actor_kind"] = "reporter" if actor["id"] == author["id"] else "other_user"
            else:
                data["actor_kind"] = "other"
        elif kind == "renamed":
            data.update(before=clean(e["rename"]["from"]), after=clean(e["rename"]["to"]))
        elif kind not in ("reopened", "closed", "marked_as_duplicate", "unmarked_as_duplicate"):
            continue
        events[e["id"]] = data
    if p % 10 == 0:
        print(p, len(events), flush=True)
    if len(items) < 100:
        break
    time.sleep(0.22)
else:
    raise RuntimeError("pagination capped; check oldest date")
ordered = sorted(events.values(), key=lambda e: (e["at"], e["id"]))
save(LOCAL / "events.json", ordered)
print(len(ordered), ordered[0]["at"], Counter(e["kind"] for e in ordered))
