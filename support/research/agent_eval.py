"""Score decisions against synthetic expectations. --live explicitly enables paid official requests."""

import argparse
import json
from datetime import UTC, datetime
from statistics import median
from time import perf_counter

from desk import demo
from desk.database import ROOT, connect
from desk.diagnosis import Investigation, digest, local
from desk.model import MODEL, SYSTEM, TOOLS, ModelError, deepseek, peak_cny
from research.isolated import isolated
from research.scenarios import CASES

DIR = ROOT / "evidence"


def evaluate(cases, live=False, resume=False):
    partial = ROOT / ".local" / "agent-partial.json"
    signature = digest([MODEL, SYSTEM, TOOLS, cases])
    data = []
    if resume:
        existing = json.loads(partial.read_text("utf-8"))
        if existing["signature"] != signature:
            raise ValueError("The prompt or scenario set has changed.")
        data = existing["rows"]
    with isolated(index=True):
        with connect() as db:
            demo.approved_guide(db)
            n = db.execute("SELECT count(*) AS n FROM upstream").fetchone()["n"]
            if not n:
                raise RuntimeError("Index public cases first.")
        for i, (kind, title, body, version, device, expected, area) in enumerate(cases):
            case = {
                "topic": title,
                "body": body,
                "product_version": version,
                "device": device,
                "updates": [],
            }
            if i < len(data):
                r = data[i]
                if (r["kind"], r["input_sha"], r["expected"], r["expected_area"]) != (
                    kind,
                    digest(case),
                    expected,
                    area,
                ):
                    raise ValueError("Existing run does not match the evaluation inputs.")
                continue
            session = Investigation(case, "demo", connect)
            start = perf_counter()
            try:
                result = (deepseek if live else local)(session)
                actual = result["action"]
                details = {
                    "area": result["area"],
                    "gate": result["gate"],
                    "summary": result["summary"],
                    "message": result["message"],
                    "guide_id": result["guide_id"],
                    "related": result["related"],
                }
            except Exception as exc:  # noqa: BLE001 -- failed cases stay in the denominator
                actual = "failed"
                details = {"error": str(exc) if isinstance(exc, ModelError) else type(exc).__name__}
            elapsed = round(1000 * (perf_counter() - start))
            item = dict(
                kind=kind,
                input_sha=digest(case),
                case=case,
                expected=expected,
                expected_area=area,
                actual=actual,
                ms=elapsed,
                trace=session.trace,
                usage=session.usage,
                **details,
            )
            data.append(item)
            print(
                kind,
                expected,
                actual,
                details.get("area", "-"),
                elapsed,
                details.get("error", ""),
                flush=True,
            )
            if live:
                partial.write_text(
                    json.dumps({"signature": signature, "rows": data}, ensure_ascii=False, indent=1),
                    encoding="utf-8",
                )
                if len(data) >= 2 and all(r["actual"] == "failed" for r in data):
                    raise RuntimeError("Stop after two consecutive startup failures.")
    return n, data


def summary(rows):
    usage = [u for r in rows for u in r["usage"]]
    return {
        "n": len(rows),
        "always_escalate": sum(x["expected"] == "escalate" for x in rows),
        "correct": sum(x["actual"] == x["expected"] for x in rows),
        "both": sum(x["actual"] == x["expected"] and x.get("area") == x["expected_area"] for x in rows),
        "inappropriate_reply": sum(
            x["actual"] == "respond" and x["expected"] != "respond" for x in rows
        ),
        "failed": sum(x["actual"] == "failed" for x in rows),
        "calls": len(usage),
        "peak_cny": peak_cny(usage),
        "median_ms": median(x["ms"] for x in rows),
        "input": sum(x["input"] for x in usage),
        "output": sum(x["output"] for x in usage),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--pilot", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--record",
        action="store_true",
        help="Write the current reference evidence after checking inputs",
    )
    args = parser.parse_args()
    if args.resume and (not args.live or args.pilot):
        parser.error("Use --resume with --live on the same full run.")
    cases = CASES[:2] if args.pilot else CASES
    count, results = evaluate(cases, args.live, args.resume)
    report = {
        "source": "synthetic",
        "at": datetime.now(UTC).isoformat(),
        "cases_sha": digest(cases),
        "engine": MODEL if args.live else "local",
        "index": count,
        "prompt_sha": digest([SYSTEM, TOOLS]) if args.live else None,
        "summary": summary(results),
        "rows": results,
    }
    print(report["summary"])
    directory = DIR if args.record else ROOT / ".local"
    path = (
        (ROOT / ".local" / "pilot.json")
        if args.pilot
        else directory / ("current.json" if args.live else "local.json")
    )
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if not (args.pilot or args.live or args.record):
        reference = json.loads((DIR / "local.json").read_text("utf-8"))
        for actual, expected in zip(results, reference["rows"], strict=True):
            for key in ("input_sha", "actual", "area", "guide_id", "related", "message"):
                if actual.get(key) != expected.get(key):
                    raise ValueError(
                        f"Local replay diverged on {actual['kind']} / {key}. Inspect {path.name}."
                    )


if __name__ == "__main__":
    main()
