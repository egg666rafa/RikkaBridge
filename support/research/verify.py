"""Independently recount reference results from per-case receipts, without calling a model."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime

from desk.database import ROOT
from desk.diagnosis import digest
from desk.embedding import MODEL_HASH, normalize
from research.agent_eval import summary
from research.benchmark import check as check_benchmark
from research.replay import corpus, load, sha
from research.scenarios import CASES
from research.triage import check as check_triage


def reference(name):
    return json.loads((ROOT / "evidence" / (name + ".json")).read_text("utf-8"))


def recount(report):
    labels = {r["id"]: r["expected"] for r in report["routing"]["rows"]}
    assert len(labels) == len(report["routing"]["rows"])
    for group, totals in report["routing"]["groups"].items():
        rows = [r for r in report["routing"]["rows"] if r["split"] == group]
        assert len(rows) == totals["n"]
        for method in ("prior", "bm25", "bge", "hybrid"):
            correct = [r for r in rows if r["predicted"][method] == r["expected"]]
            assert totals[method]["correct"] == len(correct)
            assert totals[method]["by_label"] == Counter(r["expected"] for r in correct)
    for method, stats in report["linked"]["methods"].items():
        ranks = [r["ranks"][method] for r in report["linked"]["rows"]]
        assert len(ranks) == report["linked"]["n"]
        for k in [1, 5, 10]:
            assert sum(1 for i in ranks if i and i <= k) == stats[f"hit{k}"]
        assert round(sum(1 / i for i in ranks if i) / len(ranks), 4) == stats["mrr40"]


def check_time(report):
    snapshot, events = corpus()
    rows = snapshot["issues"]
    assert sha(events) == report["events_sha"]
    assert sha([{"id": r["id"], "title": r["original"]} for r in rows]) == report["corpus_sha"]
    assert sha([normalize(x["original"]) for x in rows]) == report["inputs_sha"]
    lookup = {row["id"]: row for row in rows}
    refs = load("mentions.json")
    for item in report["linked"]["rows"]:
        query = lookup[item["query"]]
        for n in item["targets"]:
            assert lookup[n]["opened"] < query["opened"]
            assert any(
                r["comment"] in item["comment_ids"]
                and r["ref"] == n
                and r["query"] == query["id"]
                and r["at"] >= query["opened"]
                for r in refs.values()
            )
        for ranking in item["top"].values():
            assert all(lookup[n]["opened"] < query["opened"] for n in ranking)

    def majority(items):
        return Counter(r["label"] for r in items).most_common(1)[0][0]

    votes = Counter()
    for r in report["routing"]["rows"]:
        row = lookup[r["id"]]
        assert row["label_id"] == r["event"] and row["label"] == r["expected"]
        assert r["labeled"] == row["label_at"] > r["opened"] == row["opened"]
        if r["split"] == "delayed":
            assert row["actor_kind"] == "other_user"
            assert (
                datetime.fromisoformat(r["labeled"]) - datetime.fromisoformat(r["opened"])
            ).total_seconds() >= 60
        available = {
            t["id"]: t
            for t in rows
            if t["label"]
            and t["label_at"] < r["opened"]
            and t["opened"] < r["opened"]
            and (not t["removed_at"] or t["removed_at"] >= r["opened"])
        }
        assert len(available) == r["available"]
        assert majority(available.values()) == r["predicted"]["prior"]
        for method, ids in r["neighbors"].items():
            assert len(ids) <= 5 and len(ids) == len(set(ids))
            assert set(ids) <= available.keys()
            if ids:
                assert majority(available[n] for n in ids) == r["predicted"][method]
        if r["split"] == "delayed":
            k = sum(available[n]["label"] == r["predicted"]["bge"] for n in r["neighbors"]["bge"])
            votes[k, r["predicted"]["bge"] == r["expected"]] += 1
    return {
        str(k): {"correct": votes[k, True], "n": votes[k, True] + votes[k, False]} for k in [3, 4, 5]
    }


def synthetic(report):
    assert digest(CASES) == report["cases_sha"]
    rows = report["rows"]
    assert len(rows) == len(CASES)
    assert summary(rows) == report["summary"]
    for r, (kind, topic, body, version, device, expected, area) in zip(rows, CASES, strict=True):
        assert r["input_sha"] == digest(
            {"topic": topic, "body": body, "product_version": version, "device": device, "updates": []}
        )
        assert (r["kind"], r["expected"], r["expected_area"]) == (kind, expected, area)
        if r["actual"] != "failed":
            assert {"inspect_case", "search_history", "lookup_guides", "find_defects"} <= {
                x["tool"] for x in r["trace"]
            }
            if r["actual"] == "respond":
                assert any(
                    x["tool"] == "lookup_guides" and r["guide_id"] in x["ids"] for x in r["trace"]
                )
        assert "reasoning_content" not in str(r) and "Authorization" not in str(r)


def run():
    history = reference("historical")
    assert history["encoder_sha"] == MODEL_HASH
    recount(history)
    print(
        "Verified label counts and known source links",
        len(history["routing"]["rows"]),
        history["linked"]["n"],
    )
    for name in ("local", "model", "review", "current"):
        report = reference(name)
        synthetic(report)
        if name == "current":
            from desk.model import SYSTEM, TOOLS

            assert digest([SYSTEM, TOOLS]) == report["prompt_sha"]
        print(name, report["summary"])
    check_benchmark(reference("benchmark"))
    browser = reference("browser")
    assert len(browser["passed"]) == 10
    reviewed = browser["title_review"]
    assert reviewed["provider"] == "official" and reviewed["sent_fields"] == ["normalized_masked_title"]
    assert len(reviewed["details"]["usage"]) == 1
    assert reviewed["details"]["usage"][0]["finish"] == "stop"
    operator = reviewed["simulated_operator"]
    assert operator["review_id"] == reviewed["details"]["review"]["run_id"]
    assert operator["local_label"] == "enhancement" and operator["category"] == "bug"
    assert operator["model_label"] == reviewed["details"]["review"]["label"]
    live = reference("live-check")
    assert live["same_request_submissions"] == 2 and live["executions"] == 1
    assert live["state"] == "new" and live["history"] == 1 and live["run"]["status"] == "succeeded"
    print("Browser groups", len(browser["passed"]), "and asynchronous model receipt verified")
    check_triage(history, reference("triage"), full=True)
    print("Full historical input/time audit", check_time(history))


if __name__ == "__main__":
    run()
