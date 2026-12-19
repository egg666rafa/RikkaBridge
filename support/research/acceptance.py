"""Run the local release checks and bind their receipts to the tested source and fixtures."""

import hashlib
import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from importlib.metadata import version
from time import perf_counter
from xml.etree import ElementTree

from desk.database import LOCAL, ROOT, connect
from research.collect import save
from research.replay import sha


def fingerprints():
    files = [ROOT.parent / "context.py"]
    for pattern in (
        "desk/*.py",
        "desk/*.sql",
        "tests/*.py",
        "research/*.py",
        "*.ps1",
        "*.cmd",
        "pyproject.toml",
        "uv.lock",
        "compose.yaml",
        "web/*.json",
        "web/*.ts",
        "web/index.html",
        "web/src/*",
        "web/public/*",
        "web/tests/*.mjs",
        "../docs/*.html",
        "../docs/*.css",
        "../docs/*.js",
        "../docs/*.svg",
        "../docs/screens/*.png",
        "../docs/*.mp4",
        "evidence/*.json",
        "evidence/public.json.gz",
    ):
        files.extend(ROOT.glob(pattern))
    result = {}
    for path in files:
        if path.is_file() and path.name != "verification.json":
            data = path.read_bytes()
            if path.suffix not in {".gz", ".png", ".mp4"}:
                data = data.replace(b"\r\n", b"\n")
            result[path.resolve().relative_to(ROOT.parent).as_posix()] = hashlib.sha256(data).hexdigest()
    return result


def run():
    started = datetime.now(UTC)
    source = fingerprints()
    steps = []
    python = [sys.executable, "-B", "-X", "utf8", "-m"]
    for task, cmd in [
        ("ruff", [*python, "ruff", "check", "desk", "research", "tests"]),
        ("pytest", [*python, "pytest", "-q", "--junitxml=.local/pytest.xml"]),
        ("TypeScript + Vite", ["npm.cmd", "--prefix", "web", "run", "build"]),
        ("evidence audit", [*python, "research.verify"]),
        ("public data", [*python, "research.demo_data", "--check"]),
        ("Chrome", [*python, "research.browser"]),
        ("public demo", ["node", "web/tests/showcase.mjs"]),
    ]:
        start = perf_counter()
        result = subprocess.run(cmd, cwd=ROOT, check=True)
        steps.append(
            {"name": task, "code": result.returncode, "seconds": round(perf_counter() - start, 2)}
        )
    suite = ElementTree.parse(LOCAL / "pytest.xml")
    tests = [node.get("name") for node in suite.iter("testcase") if not len(node)]
    browser = json.loads((LOCAL / "browser" / "acceptance.json").read_text("utf-8"))
    assert tests and len(tests) == len(suite.findall(".//testcase"))
    assert datetime.fromisoformat(browser["at"]) >= started and browser["passed"]
    assert browser["title_review"]["provider"] == "fixture"
    if source != fingerprints():
        raise RuntimeError("Source or evidence changed during verification. Repeat verification.")
    with connect() as db:
        database = db.execute("""SELECT current_setting('server_version') AS postgres,
          (SELECT extversion FROM pg_extension WHERE extname='vector') AS pgvector,
          (SELECT value FROM metadata WHERE key='index') AS index_sha256,
          (SELECT count(*) FROM upstream) AS titles""").fetchone()
    report = {
        "started_utc": started.isoformat(),
        "finished_utc": datetime.now(UTC).isoformat(),
        "source_and_inputs_sha256": sha(source),
        "artifacts": source,
        "environment": {
            "python": platform.python_version(),
            "chrome": browser["chrome"],
            "node": subprocess.check_output(["node", "--version"], text=True).strip(),
            **{p: version(p) for p in ("fastapi", "onnxruntime", "fastmcp", "pytest")},
            **database,
        },
        "steps": steps,
        "tests": tests,
        "browser_groups": browser["passed"],
        "title_review": browser["title_review"]["provider"],
    }
    save(LOCAL / "verification.json", report)
    print(
        f"Verified {len(tests)} tests, {len(browser['passed'])} Chrome groups · .local/verification.json"
    )


if __name__ == "__main__":
    run()
