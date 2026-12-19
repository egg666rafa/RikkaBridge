"""Read public upstream issue metadata through gh. No credentials, log bodies or identities on disk."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REPO = "rikkahub/rikkahub"
LOCAL = ROOT / ".local"
MARKS = {"bug", "enhancement", "duplicate", "question", "invalid", "wontfix"}


def page(path):
    result = subprocess.run(
        ["gh", "api", f"repos/{REPO}/{path}"], capture_output=True, timeout=45, check=False
    )
    if result.returncode:
        raise RuntimeError(f"gh api {path}: {result.stderr.decode(errors='replace')[:160]}")
    return json.loads(result.stdout)


def clean(text):
    text = re.sub(r"https?://\S+|[\w.+-]+@[\w.-]+|(?i:sk-|gh[pousr]_)\S+|\b\d{9,}\b", "[…]", text)
    return re.sub(r"\s+", " ", text).strip()[:150]


def collect(anonymous=False):
    rows = {}
    for p in range(1, 41):
        query = f"issues?state=all&per_page=100&sort=created&direction=desc&page={p}"
        if anonymous:
            request = Request(
                f"https://api.github.com/repos/{REPO}/{query}", headers={"User-Agent": "rikka-support"}
            )
            with urlopen(request, timeout=45) as response:
                items = json.load(response)
        else:
            items = page(query)
        for item in items:
            if "pull_request" in item:
                continue
            num = item["number"]
            rows[num] = {
                "id": num,
                "title": clean(item["title"]),
                "opened": item["created_at"],
                "closed": item["closed_at"],
                "reason": item["state_reason"],
                "comments": item["comments"],
                "labels": sorted(x["name"] for x in item["labels"] if x["name"] in MARKS),
            }
        print(f"page {p}: {len(rows)} issues", flush=True)
        if len(items) < 100:
            break
    else:
        raise RuntimeError("Issue pagination capped, no snapshot written.")
    return sorted(rows.values(), key=lambda x: (x["opened"], x["id"]))


def save(path, data):
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tmp.replace(path)


def links(issues):
    """Extract earlier issue numbers cited in later comments, not diagnoses or duplicate labels."""
    path = LOCAL / "mentions.json"
    by_id = {x["id"]: x for x in issues}
    out = {}
    # Repository-wide comments have a separate rate limit from search. Never persist bodies.
    for p in range(1, 101):
        items = page(f"issues/comments?sort=created&direction=asc&per_page=100&page={p}")
        for item in items:
            n = int(item["issue_url"].split("/")[-1])
            if n not in by_id:
                continue
            body = re.sub(r"(?s)```.*?```|`[^`]*`", "", item["body"] or "")
            refs = re.findall(
                r"(?<![\w/])#(\d{1,5})\b|github\.com/rikkahub/rikkahub/issues/(\d+)", body, re.IGNORECASE
            )
            for a, b in refs:
                ref = int(a or b)
                if ref in by_id and by_id[ref]["opened"] < by_id[n]["opened"]:
                    out[str(item["id"]) + "-" + str(ref)] = {
                        "query": n,
                        "ref": ref,
                        "at": item["created_at"],
                        "comment": item["id"],
                    }
        if p % 5 == 0:
            print(f"page {p}: {len(out)} links", flush=True)
        if len(items) < 100:
            save(path, out)
            break
        time.sleep(0.25)
    else:
        raise RuntimeError("Comment pagination capped, no snapshot written.")
    print(f"{len(out)} links / {len({v['query'] for v in out.values()})} queries")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--links", action="store_true")
    parser.add_argument(
        "--anonymous", action="store_true", help="Collect public issue titles without GitHub CLI"
    )
    args = parser.parse_args()
    path = LOCAL / "issues.json"
    if not args.links:
        save(
            path, {"repo": REPO, "at": datetime.now(UTC).isoformat(), "issues": collect(args.anonymous)}
        )
    else:
        links(json.loads(path.read_text("utf-8"))["issues"])
