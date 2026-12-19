"""Evaluate past-only retrieval against public evidence. No calls to a hosted model."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from datetime import datetime

import numpy as np

from desk.embedding import LOCAL, MODEL_HASH, ROOT, TOKENIZER_HASH, encoder, normalize
from desk.retrieval import Lexical, fusion

# Fixed before scoring. Read public comments, excluded acknowledgements, loose suggestions,
# unrelated numbers and links to contrasting problems. These are candidate links, not diagnoses.
DUPLICATE = {
    175: 84,
    187: 185,
    203: 202,
    285: 280,
    290: 268,
    363: 332,
    394: 332,
    1056: 1049,
    1079: 826,
    1202: 826,
    1219: 1212,
    1249: 1212,
    1264: 1213,
}
RELATED = {1041: [680], 1794: [1787], 1889: [1314, 1820], 2214: [1140, 1663], 1887: [1508], 2320: [1475]}
LABELS = {"bug", "enhancement"}
REPORT = ROOT / "evidence" / "historical.json"
PUBLIC = ROOT / "evidence" / "public.json.gz"


def load(name):
    if name in ("issues.json", "events.json", "mentions.json"):
        return json.loads(gzip.decompress(PUBLIC.read_bytes()))[name]
    return json.loads((LOCAL / name).read_text("utf-8"))


def sha(data):
    return hashlib.sha256(
        json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def corpus():
    snapshot = load("issues.json")
    rows = snapshot["issues"]
    events = load("events.json")
    groups = defaultdict(list)
    for ev in events:
        if ev["at"] < snapshot["at"][:19] + "Z":
            groups[ev["issue"]].append(ev)
    for row in rows:
        history = groups[row["id"]]
        rename = next((e for e in history if e["kind"] == "renamed"), None)
        row["original"] = rename["before"] if rename else row["title"]
        # Predict the first observed routing label, never feed current labels into retrieval.
        first = next((e for e in history if e["kind"] == "labeled" and e["label"] in LABELS), None)
        row["label"] = first["label"] if first else None
        row["label_at"] = first["at"] if first else None
        row["label_id"] = first["id"] if first else None
        row["actor_kind"] = first.get("actor_kind") if first else None
        row["removed_at"] = next(
            (
                e["at"]
                for e in history
                if e["kind"] == "unlabeled" and e["label"] == row["label"] and e["at"] >= row["label_at"]
            ),
            None,
        )
    return snapshot, events


def embed(texts):
    fingerprint = sha(["single-v1", MODEL_HASH, TOKENIZER_HASH, [normalize(s) for s in texts]])
    target = LOCAL / ("vectors-" + fingerprint[:16] + ".npy")
    if not target.exists():
        result = []
        # Dynamic quantization depends on other rows in a batch. Keep future titles
        # from affecting earlier vectors and match the live single-query path.
        for text in texts:
            result.append(encoder().batch([text]))
        values = np.concatenate(result)
        if not np.allclose(np.linalg.norm(values, axis=1), 1):
            raise ValueError("BGE output normalization failed")
        np.save(target, values)
    return np.load(target, allow_pickle=False)


def run(target=REPORT):
    snapshot, events = corpus()
    rows = snapshot["issues"]
    refs = load("mentions.json")
    original = [{"id": r["id"], "title": r["original"]} for r in rows]
    mat = embed([x["title"] for x in original])
    pos = {r["id"]: i for i, r in enumerate(rows)}

    def ranks(i, eligible):
        q = original[i]["title"]
        lex = Lexical([original[j] for j in eligible]).rank(q)
        sem = [
            rows[eligible[k]]["id"] for k in np.argsort(-(mat[eligible] @ mat[i]), kind="stable")[:40]
        ]
        return {"bm25": lex, "bge": sem, "hybrid": fusion(lex, sem)}

    # No comment text, resolution, current tags, or future issues in the index.
    links = []
    for q, targets in sorted(({k: [v] for k, v in DUPLICATE.items()} | RELATED).items()):
        if q not in pos:
            raise ValueError(f"missing query {q}")
        i = pos[q]
        earlier = [j for j in range(i) if rows[j]["opened"] < rows[i]["opened"]]
        evidence = [v["comment"] for v in refs.values() if v["query"] == q and v["ref"] in targets]
        assert all(
            pos[n] in earlier and any(v["query"] == q and v["ref"] == n for v in refs.values())
            for n in targets
        )
        methods = ranks(i, earlier)
        links.append(
            {
                "query": q,
                "targets": targets,
                "kind": "duplicate" if q in DUPLICATE else "related",
                "comment_ids": sorted(set(evidence)),
                "available": len(earlier),
                "ranks": {
                    k: next((p for p, n in enumerate(v[:40], 1) if n in targets), None)
                    for k, v in methods.items()
                },
                "top": {k: v[:5] for k, v in methods.items()},
            }
        )
    summary = {}
    for method in ("bm25", "bge", "hybrid"):
        positions = [x["ranks"][method] or math.inf for x in links]
        summary[method] = {
            "hit1": sum(i <= 1 for i in positions),
            "hit5": sum(i <= 5 for i in positions),
            "hit10": sum(i <= 10 for i in positions),
            "mrr40": round(sum(1 / i for i in positions) / len(positions), 4),
        }
    print("linked issues", len(links), summary, flush=True)

    # Select the last 180 eligible later-labeled issues, with the newest 60 kept for a separate readout.
    # All votes use only the first label actually recorded before the query appeared.
    candidates = [
        i
        for i, r in enumerate(rows)
        if r["label"]
        and r["label_at"] > r["opened"]
        and len(normalize(r["original"])) >= 5
        and i > 150
        and r["id"] not in DUPLICATE | RELATED
    ]
    selected = candidates[-180:]
    # The upstream templates supply labels to reporters. Separately evaluate later decisions
    # by another user, excluding explicit category prefixes and all linked queries.
    delayed = [
        i
        for i in candidates
        if rows[i]["actor_kind"] == "other_user"
        and (
            datetime.fromisoformat(rows[i]["label_at"]) - datetime.fromisoformat(rows[i]["opened"])
        ).total_seconds()
        >= 60
        and not re.match(
            r"^\s*[\[【#]*\s*(?:bug|feat|enhancement|问题反馈|功能请求|功能建议|缺陷)",
            rows[i]["original"],
            re.IGNORECASE,
        )
        and i not in selected
    ]
    assert len(selected) == 180 and len(delayed) > 0
    routings = []
    for idx, i in enumerate(selected + delayed):
        row = rows[i]
        available = [
            j
            for j in range(i)
            if rows[j]["label"]
            and rows[j]["label_at"] < row["opened"]
            and (not rows[j]["removed_at"] or rows[j]["removed_at"] >= row["opened"])
        ]
        methods = ranks(i, available)

        def vote(ids):
            return Counter(rows[pos[n]]["label"] for n in ids).most_common(1)[0][0]

        predicted = {"prior": vote([rows[j]["id"] for j in available])}
        for method, ids in methods.items():
            predicted[method] = vote(ids[:5]) if ids else predicted["prior"]
        routings.append(
            {
                "id": row["id"],
                "opened": row["opened"],
                "expected": row["label"],
                "event": row["label_id"],
                "actor_kind": row["actor_kind"],
                "labeled": row["label_at"],
                "available": len(available),
                "split": "delayed"
                if idx >= len(selected)
                else "future"
                if idx >= len(selected) - 60
                else "earlier",
                "predicted": predicted,
                "neighbors": {k: v[:5] for k, v in methods.items()},
            }
        )
    counts = {}
    for group in ("earlier", "future", "delayed"):
        bucket = [x for x in routings if x["split"] == group]
        counts[group] = {"n": len(bucket), "labels": dict(Counter(x["expected"] for x in bucket))}
        counts[group]["actor_kinds"] = dict(Counter(x["actor_kind"] for x in bucket))
        for name in predicted:
            good = [x for x in bucket if x["expected"] == x["predicted"][name]]
            counts[group][name] = {
                "correct": len(good),
                "by_label": dict(Counter(x["expected"] for x in good)),
            }
    result = {
        "source": "github-public-metadata",
        "repository": snapshot["repo"],
        "snapshot": snapshot["at"],
        "issues": len(rows),
        "events": len(events),
        "title_hits": sum(
            bool(re.search("MCP|工具调用|tool call", r["title"], re.IGNORECASE)) for r in rows
        ),
        "event_kinds": dict(Counter(e["kind"] for e in events)),
        "mentions": len(refs),
        "corpus_sha": sha(original),
        "encoder_sha": MODEL_HASH,
        "encoding": "one normalized title per ONNX inference",
        "tokenizer_sha": TOKENIZER_HASH,
        "events_sha": sha(events),
        "inputs_sha": sha([normalize(x["title"]) for x in original]),
        "query_sha": sha([r["id"] for r in routings]),
        "evaluation": "original titles, past only, first observed future label, k=5",
        "linked": {"n": len(links), "methods": summary, "rows": links},
        "routing": {"groups": counts, "rows": routings},
    }
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if target != REPORT and result != json.loads(REPORT.read_text("utf-8")):
        raise ValueError("Replayed results differ from the reference. Inspect .local/replay.json.")
    print(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--record", action="store_true", help="Replace the reference evidence after verification"
    )
    run(REPORT if parser.parse_args().record else LOCAL / "replay.json")
