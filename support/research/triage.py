"""Exploratory tie-breaker, after seeing BGE performance. One request per ambiguous public title."""

import argparse
import json
from datetime import UTC, datetime
from statistics import median

import httpx

from desk.database import LOCAL, ROOT
from desk.diagnosis import mask
from desk.embedding import normalize
from desk.model import CATEGORY, MODEL, ModelError, classify, official, peak_cny
from research.collect import save
from research.replay import REPORT, corpus, sha

GROUPS = ("delayed", "future")
RECEIPT = ROOT / "evidence" / "triage.json"


def subset(history, include_clear=False):
    snapshot, events = corpus()
    rows = snapshot["issues"]
    assert sha(events) == history["events_sha"]
    assert sha([{"id": r["id"], "title": r["original"]} for r in rows]) == history["corpus_sha"]
    lookup = {row["id"]: row for row in rows}
    selected = []
    for split in GROUPS:
        for row in history["routing"]["rows"]:
            if row["split"] != split:
                continue
            label = row["predicted"]["bge"]
            if include_clear or sum(lookup[n]["label"] == label for n in row["neighbors"]["bge"]) == 3:
                selected.append((row["id"], mask(normalize(lookup[row["id"]]["original"]))))
    return selected


def score(history, receipts):
    results = {r["id"]: r for r in receipts}
    assert len(results) == len(receipts)
    groups = {}
    for key in GROUPS:
        all_rows = [x for x in history["routing"]["rows"] if x["split"] == key]
        rows = [x for x in all_rows if results[x["id"]]["selected"]]
        all_usage = [u for x in all_rows for u in results[x["id"]]["usage"]]
        usage = [u for x in rows for u in results[x["id"]]["usage"]]
        fixed = hurt = before = failures = 0
        for x in rows:
            actual = results[x["id"]]["label"]
            assert actual in (None, "bug", "enhancement")
            correct = x["predicted"]["bge"] == x["expected"]
            before += correct
            if actual is None:
                failures += 1
                continue  # An unavailable second opinion leaves the BGE reference in place.
            fixed += not correct and actual == x["expected"]
            hurt += correct and actual != x["expected"]
        base = sum(x["predicted"]["bge"] == x["expected"] for x in all_rows)
        groups[key] = {
            "total": len(all_rows),
            "selected": len(rows),
            "before": before,
            "after": before + fixed - hurt,
            "corrected": fixed,
            "regressed": hurt,
            "failures": failures,
            "base": base,
            "combined": base + fixed - hurt,
            "all_correct": sum(results[x["id"]]["label"] == x["expected"] for x in all_rows),
            "all_failures": sum(results[x["id"]]["label"] is None for x in all_rows),
            "all_peak_cny": peak_cny(all_usage),
            "all_input": sum(u["input"] for u in all_usage),
            "all_output": sum(u["output"] for u in all_usage),
            "peak_cny": peak_cny(usage),
            "median_ms": median(u["ms"] for u in usage) if usage else None,
        }
    assert sum(x["total"] for x in groups.values()) == len(results)
    return groups


def comparisons(history, receipts):
    """Replay broader review policies on the same fixed calls. Random is an expectation."""
    lookup = {x["id"]: x for x in corpus()[0]["issues"]}
    received = {r["id"]: r for r in receipts}
    comparison = {}
    for key in GROUPS:
        group = [x for x in history["routing"]["rows"] if x["split"] == key]
        cases = []
        for x in group:
            local = x["predicted"]["bge"]
            earlier = x["neighbors"]["bge"]
            assert len(earlier) == 5
            vote = sum(lookup[n]["label"] == local for n in earlier)
            row = received[x["id"]]
            cases.append(
                {
                    "id": x["id"],
                    "title": mask(lookup[x["id"]]["original"]),
                    "votes": vote,
                    "expected": x["expected"],
                    "local": local,
                    "model": row["label"],
                }
            )
        base = sum(x["local"] == x["expected"] for x in cases)
        change = {
            x["id"]: int((x["model"] or x["local"]) == x["expected"]) - int(x["local"] == x["expected"])
            for x in cases
        }
        policies = []
        for limit in (2, 3, 4, 5):
            picked = [x["id"] for x in cases if x["votes"] <= limit]
            usage = [u for n in picked for u in received[n]["usage"]]
            policies.append(
                {
                    "threshold": limit,
                    "calls": len(picked),
                    "hits": base + sum(change[n] for n in picked),
                    "fixed": sum(change[n] == 1 for n in picked),
                    "regressed": sum(change[n] == -1 for n in picked),
                    "uniform_expected": round(base + sum(change.values()) * len(picked) / len(group), 1),
                    "peak_cny": peak_cny(usage),
                }
            )
        comparison[key] = {"policies": policies, "cases": cases}
    return comparison


def check(history, report, full=False):
    assert report["source"] == "public-original-titles" and report["prompt_sha"] == sha(CATEGORY)
    assert report["history_sha"] == sha(history)
    rows = report["rows"]
    assert report["inputs_sha"] == sha([(r["id"], r["input_sha"]) for r in rows])
    if full:
        assert report["inputs_sha"] == sha([(n, sha(t)) for n, t in subset(history, True)])
        assert [r["id"] for r in rows if r["selected"]] == [n for n, _ in subset(history)]
    for row in rows:
        if row["label"]:
            assert len(row["usage"]) == 1 and row["usage"][0]["finish"] == "stop"
    assert score(history, rows) == report["groups"]
    assert comparisons(history, rows) == report["comparison"]
    print("Selective review", report["groups"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--live", action="store_true", help="Bill one official API request per selected title"
    )
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--reuse", help="Reuse prior official calls with identical model, prompt and input hash"
    )
    args = parser.parse_args()
    history = json.loads(REPORT.read_text("utf-8"))
    if not args.live:
        check(history, json.loads(RECEIPT.read_text("utf-8")), full=True)
        return
    selected = subset(history, True)
    ambiguous = {n for n, _ in subset(history)}
    assert len(selected) == 293 and len(ambiguous) == 88
    path = LOCAL / "triage.json"
    plan = {
        "source": "public-original-titles",
        "history_sha": sha(history),
        "policy": "BGE vote 3/5 only versus all titles; one normalized masked title per request, no IDs, examples or labels",
        "model": MODEL,
        "prompt_sha": sha(CATEGORY),
        "inputs_sha": sha([(n, sha(t)) for n, t in selected]),
    }
    receipts = []
    cache = {}
    if args.reuse:
        from pathlib import Path

        reusable = json.loads(Path(args.reuse).read_text("utf-8"))
        assert all(reusable[k] == v for k, v in plan.items() if k in {"model", "source", "prompt_sha"})
        cache = {(r["id"], r["input_sha"]): r for r in reusable["rows"] if r["label"]}
    if args.resume:
        previous = json.loads(path.read_text("utf-8"))
        assert all(previous[k] == v for k, v in plan.items())
        receipts = previous["rows"]
    save(path, dict(plan, rows=receipts))
    print("Frozen inputs", plan["inputs_sha"], len(selected), flush=True)
    with official() as client:
        for i, (n, text) in enumerate(selected):
            if i < len(receipts):
                assert (receipts[i]["id"], receipts[i]["input_sha"]) == (n, sha(text))
                continue
            if (n, sha(text)) in cache:
                receipts.append({**cache[n, sha(text)], "selected": n in ambiguous, "reused": True})
                continue
            usage = []
            item = {
                "id": n,
                "input_sha": sha(text),
                "usage": usage,
                "label": None,
                "selected": n in ambiguous,
            }
            try:
                item["label"] = classify(client, text, usage)
            except (ModelError, httpx.TransportError) as exc:
                item["error"] = type(exc).__name__
            receipts.append(item)
            save(path, dict(plan, rows=receipts))
            if len(receipts) >= 2 and not any(x["label"] for x in receipts[-2:]):
                raise RuntimeError("Stopped after two consecutive API failures.")
            if (i + 1) % 10 == 0:
                print("Processed", i + 1, flush=True)
    report = dict(
        plan,
        at=datetime.now(UTC).isoformat(),
        rows=receipts,
        groups=score(history, receipts),
        comparison=comparisons(history, receipts),
    )
    check(history, report, full=True)
    save(path, report)


if __name__ == "__main__":
    main()
