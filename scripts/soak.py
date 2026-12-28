#!/usr/bin/env python3
"""Soak test of the running demo: strategy switches, incidents and ambulances for an hour.

    python scripts/soak.py [--minutes 60] [--out _local/soak]

Needs `make demo`, Playwright and Google Chrome. A browser stays on the live page all the time. Every
command goes through the public API, as the dashboard sends it. Fails (exit 1) when a container
restarts, a log shows a traceback, the browser reports an error, a signal rule is broken, the
simulation goes silent, or a container's memory keeps growing after the first ten minutes.
"""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import itertools
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SERVICES = ("backend", "dashboard", "ai-bridge", "mosquitto", "controllers", "briefing", "fake-camera")  # fmt: skip
STRATEGIES = ("max_pressure", "optimised_fixed", "fixed_time", "actuated", "webster")
SETTLE_MIN = 10.0
GROWTH = (1.25, 60.0)  # more than 25 % and more than 60 MB above the settled level is a leak


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=True).stdout


def megabytes(text: str) -> float:
    value, unit = re.match(r"([\d.]+)\s*([KMG]i?B|B)", text).groups()
    return float(value) * {"B": 1e-6, "K": 1e-3, "M": 1.0, "G": 1e3}[unit[0]]


def memory(names: dict[str, str]) -> dict[str, float]:
    rows = docker("stats", "--no-stream", "--format", "{{.Name}}\t{{.MemUsage}}", *names.values())
    back = {v: k for k, v in names.items()}
    return {back[n]: megabytes(m) for n, m in (r.split("\t") for r in rows.splitlines())}


class Api:
    def __init__(self, base: str, user: str, password: str) -> None:
        self.base, self.login = f"{base}/api/v1", (user, password)
        self.token = None

    def call(self, method: str, path: str, body: dict | None = None):
        for attempt in (0, 1):
            if self.token is None:
                self.token = self._send("POST", "/auth/login", dict(
                    zip(("username", "password"), self.login, strict=True)))["access_token"]  # fmt: skip
            try:
                return self._send(method, path, body)
            except urllib.error.HTTPError as e:
                if e.code != 401 or attempt:
                    raise
                self.token = None  # the session ended: sign in once more
        return None

    def _send(self, method: str, path: str, body: dict | None):
        head = {"content-type": "application/json"}
        if self.token:
            head["authorization"] = f"Bearer {self.token}"
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data, head, method=method)
        raw = urllib.request.urlopen(req, timeout=20).read()
        return json.loads(raw) if raw else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--minutes", type=float, default=60.0)
    ap.add_argument("--url", default="http://localhost:3000")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--project", default="smart-corridor")
    ap.add_argument("--env-file", type=Path, default=ROOT / ".env")
    ap.add_argument("--out", type=Path, default=ROOT / "_local" / "soak")
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright
    from screenshots import login_of

    user, password = login_of(args.env_file)
    api = Api(args.api, user, password)
    names = {s: f"{args.project}-{s}-1" for s in SERVICES}
    began = {s: docker("inspect", "-f", "{{.State.StartedAt}}|{{.RestartCount}}", n)
             for s, n in names.items()}  # fmt: skip
    corridor = yaml.safe_load(
        (ROOT / "simulation" / "network" / "izmir_twin_v2" / "corridor.yaml").read_text("utf-8")
    )
    streets = next(iter(corridor["routes"].values()))["edges"]
    problems: list[str] = []
    counts = {"switch": 0, "incident": 0, "ambulance": 0, "applied": 0, "rejected": 0}
    samples: list[tuple[float, dict[str, float]]] = []
    strategies, places = itertools.cycle(STRATEGIES), itertools.cycle(streets[1:-1:2])
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    t0 = time.time()

    def send(kind: str, page, **body) -> None:
        cid = api.call("POST", "/ai/control", body)["command_id"]
        counts[kind] += 1
        for _ in range(30):  # the bridge answers in the runtime message
            last = (api.call("GET", "/ai/runtime") or {}).get("last_command") or {}
            if last.get("command_id") == cid and last.get("result") in ("applied", "rejected"):
                counts[last["result"]] += 1
                return
            page.wait_for_timeout(1000)
        problems.append(f"{kind}: no answer from the simulation within 30 s")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: problems.append(f"page error: {e}"))
        page.on("console", lambda m: m.type == "error"
                and problems.append(f"console: {m.text[:200]}"))  # fmt: skip
        page.goto(args.url)
        page.fill("input[autocomplete=username], input[name=username]", user)
        page.fill("input[type=password]", password)
        page.click("button[type=submit]")
        page.wait_for_selector("nav.tabs", timeout=30000)
        page.click("#tab-live")
        send("switch", page, command="set_speed", speed=2)
        sim_before, step = -1.0, 0
        while (minute := (time.time() - t0) / 60) < args.minutes:
            action = step % 4
            if action == 0:
                send("switch", page, command="set_controller", controller=next(strategies))
            elif action == 1:
                send("incident", page, command="inject_incident", link_id=next(places), lane=0,
                     duration_s=180)  # fmt: skip
            elif action == 2:
                send("ambulance", page, command="dispatch_emergency", vehicle_type="ambulance")
            samples.append((minute, memory(names)))
            now = float((api.call("GET", "/ai/runtime") or {}).get("sim_time_s") or 0)
            if now == sim_before:
                problems.append(f"minute {minute:.0f}: the simulation time stands still")
            sim_before = now
            print(f"{minute:5.1f} min, {counts}, " + ", ".join(
                f"{k} {v:.0f} MB" for k, v in samples[-1][1].items()), flush=True)  # fmt: skip
            step += 1
            page.wait_for_timeout(35000)
        page.screenshot(path=str(args.out.with_suffix(".png")))
        browser.close()

    for s, n in names.items():
        if docker("inspect", "-f", "{{.State.StartedAt}}|{{.RestartCount}}", n) != began[s]:
            problems.append(f"{s} restarted")
        log = subprocess.run(
            ["docker", "logs", "--since", since, n], capture_output=True, text=True
        )
        text = log.stdout + log.stderr
        for word in ("Traceback", "CONFLICTING", "safety violation", "panic"):
            if word.lower() in text.lower():
                problems.append(f"{s}: {word!r} in the log")
    growth = {}
    for s in names:
        settled = [m[s] for t, m in samples if SETTLE_MIN <= t < SETTLE_MIN + 10]
        late = [m[s] for t, m in samples if t >= args.minutes - 10]
        if settled and late:
            a, b = statistics.fmean(settled), statistics.fmean(late)
            growth[s] = {"after_10_min_mb": round(a, 1), "at_the_end_mb": round(b, 1)}
            if b > GROWTH[0] * a and b - a > GROWTH[1]:
                problems.append(f"{s}: memory grew from {a:.0f} to {b:.0f} MB")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    result = {"began": since, "minutes": round((time.time() - t0) / 60, 1), "commands": counts,
              "memory": growth, "problems": sorted(set(problems))}  # fmt: skip
    args.out.with_suffix(".json").write_text(json.dumps(result, indent=1) + "\n", "utf-8")
    print(json.dumps(result, indent=1))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
