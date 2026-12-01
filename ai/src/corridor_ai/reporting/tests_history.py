"""Test-suite size per merged PR (pytest --collect-only on each develop merge) and a full run."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET
from io import BytesIO
from pathlib import Path

from corridor_ai.common.paths import AI_DIR, REPO_ROOT


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, check=True, capture_output=True,
                          text=True).stdout  # fmt: skip


def merges(branch: str = "develop") -> list[dict]:
    """First-parent merge commits of `branch` whose message names a PR (oldest first)."""
    out = []
    for line in _git("log", "--first-parent", branch, "--format=%h|%ad|%s",
                     "--date=short").splitlines():  # fmt: skip
        sha, date, subj = line.split("|", 2)
        m = re.search(r"Merge pull request #(\d+)", subj)
        if m:
            out.append({"commit": sha, "date": date, "pr": int(m.group(1))})
    return out[::-1]


def _collect(ai_dir: Path, marker: str) -> int | None:
    env = os.environ | {"PYTHONPATH": str(ai_dir / "src")}
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p",
                        "no:cacheprovider", "-m", marker, "tests"], cwd=ai_dir, env=env,
                       capture_output=True, text=True)  # fmt: skip
    if re.search(r"\d+ errors? (during collection|in )", r.stdout):
        return None  # a module failed to import: do not report a partial count
    m = re.search(r"(\d+)(?:/\d+)? tests? collected", r.stdout)
    if m:
        return int(m.group(1))
    return 0 if "no tests collected" in r.stdout else None


def count_at(commit: str) -> dict:
    """Unit (not sumo) and SUMO test counts at `commit` (collection only, nothing runs)."""
    # ai/ plus shared/ (some test modules read shared/contracts at import time)
    data = subprocess.run(["git", "archive", commit, "ai", "shared"], cwd=REPO_ROOT,
                          check=True, capture_output=True).stdout  # fmt: skip
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=BytesIO(data)) as tf:
            tf.extractall(tmp, filter="data")
        ai = Path(tmp) / "ai"
        return {"unit": _collect(ai, "not sumo"), "sumo": _collect(ai, "sumo")}


def history() -> list[dict]:
    rows = []
    for m in merges():
        c = count_at(m["commit"])
        rows.append(m | c | {"total": (c["unit"] or 0) + (c["sumo"] or 0)})
    return rows


def run_suite(junit_dir: Path) -> dict:
    """Run the full ai test suite (unit, then SUMO) and count outcomes from JUnit XML."""
    out = {}
    for label, marker in (("unit", "not sumo"), ("sumo", "sumo")):
        xml = junit_dir / f"junit_{label}.xml"
        subprocess.run([sys.executable, "-m", "pytest", "tests", "-m", marker, "-q", "-p",
                        "no:cacheprovider", f"--junitxml={xml}"], cwd=AI_DIR,
                       capture_output=True, text=True)  # fmt: skip
        out[label] = junit_counts(xml)
    return out


def junit_counts(xml: Path) -> dict:
    root = ET.parse(xml).getroot()
    suites = [root] if root.tag == "testsuite" else list(root)
    tot = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0, "time_s": 0.0}
    for s in suites:
        for k in ("tests", "failures", "errors", "skipped"):
            tot[k] += int(s.get(k, 0))
        tot["time_s"] += float(s.get("time", 0))
    tot["passed"] = tot["tests"] - tot["failures"] - tot["errors"] - tot["skipped"]
    return tot


def junit_cases(xml: Path) -> dict[str, str]:
    """name -> 'passed' / 'failed' / 'skipped' for every test case."""
    res = {}
    for tc in ET.parse(xml).getroot().iter("testcase"):
        status = "passed"
        if tc.find("failure") is not None or tc.find("error") is not None:
            status = "failed"
        elif tc.find("skipped") is not None:
            status = "skipped"
        res[tc.get("name")] = status
    return res
