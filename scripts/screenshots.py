#!/usr/bin/env python3
"""Screenshots of every dashboard tab for the presentation checks (local only, gitignored).

    python scripts/screenshots.py [--url http://localhost:3000] [--out DIR]

Needs the running demo (make demo), Playwright (`pip install playwright`) and Google Chrome.
Logs in with the first AUTH_USERS entry of .env (never printed) and takes each tab at 1440x900
and 1280x720, in the light and the dark theme, English. The pictures are of the SIMULATION
dashboard (no camera images exist in it); they stay in _local/ and never go into git.
Browser errors and pages wider than the window are reported, and the exit code is then 1.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIZES = [(1440, 900), (1280, 720)]


def login_of(env_file: Path) -> tuple[str, str]:
    for line in env_file.read_text("utf-8").splitlines():
        if line.startswith("AUTH_USERS="):
            user, password, _ = line.split("=", 1)[1].split(";")[0].split(":")
            return user, password
    raise SystemExit("AUTH_USERS missing in .env (run scripts/init_env.py)")


def states(page, out: Path, wait: float) -> None:
    """Live control and Congestion while the controls are in use (changes the simulation)."""

    def shot(name: str) -> None:
        for tab in ("live", "analytics"):
            page.click(f"#tab-{tab}")
            page.wait_for_timeout(1000 * wait)
            page.screenshot(path=str(out / f"state_{name}_{tab}.png"), full_page=True)
            print(out / f"state_{name}_{tab}.png")
        page.click("#tab-live")

    page.click("#tab-live")
    page.get_by_label("Shadow baseline").click()  # ticked once confirmed; both warm up again
    page.wait_for_selector("text=/both columns are simulations/", timeout=300000)
    page.get_by_role("button", name="×8").click()
    page.wait_for_selector(r"text=/simulations, \d\d:\d\d/", timeout=300000)  # 10 min or more
    shot("shadow")
    page.locator("fieldset", has_text="Incident").locator("select").first.select_option(index=1)
    page.get_by_role("button", name="Block lane").click()
    page.get_by_role("button", name="×2").click()
    page.get_by_role("button", name="Send ambulance").click()
    page.wait_for_selector("text=/is blocked, clears in/", timeout=60000)
    page.wait_for_selector("[aria-label='Green wave'] .eta-time", timeout=60000)
    shot("incident_ambulance")
    page.get_by_role("button", name="B1 Optimised fixed").click()
    page.wait_for_selector("text=/^Optimised fixed[^→]*$/", timeout=120000)  # at a phase end
    shot("switched_b1")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--url", default="http://localhost:3000")
    ap.add_argument("--out", type=Path, default=ROOT / "_local" / "screenshots" / "presentation")
    ap.add_argument("--env-file", type=Path, default=ROOT / ".env")
    ap.add_argument("--wait", type=float, default=4.0, help="seconds per tab before the picture")
    ap.add_argument("--states", action="store_true",
                    help="also use the controls: shadow, incident, ambulance")  # fmt: skip
    args = ap.parse_args()
    from playwright.sync_api import sync_playwright

    user, password = login_of(args.env_file)
    args.out.mkdir(parents=True, exist_ok=True)
    problems: set[str] = set()
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        for theme in ("light", "dark"):
            for w, h in SIZES:
                page = browser.new_page(viewport={"width": w, "height": h},
                                        color_scheme=theme)  # fmt: skip
                page.on("pageerror", lambda e: problems.add(f"error: {e}"))
                page.on("console", lambda m: m.type == "error" and problems.add(
                    f"console: {m.text} {m.location.get('url', '')}"))  # fmt: skip
                page.goto(args.url)
                page.fill("input[autocomplete=username], input[name=username]", user)
                page.fill("input[type=password]", password)
                page.click("button[type=submit]")
                page.wait_for_selector("nav.tabs", timeout=20000)
                page.evaluate(f"localStorage.setItem('theme', '{theme}')")
                page.reload()
                page.wait_for_selector("nav.tabs", timeout=20000)
                ids = page.eval_on_selector_all("nav.tabs [id^=tab-]", "xs => xs.map(x => x.id)")
                for tab in (i.removeprefix("tab-") for i in ids):
                    page.click(f"#tab-{tab}")
                    time.sleep(args.wait)
                    extra = page.evaluate("(d => d.scrollWidth - d.clientWidth)"
                                          "(document.documentElement)")  # fmt: skip
                    if extra > 0:
                        problems.add(f"{tab} {w}x{h}: {extra} px wider than the window")
                    path = args.out / f"{tab}_{w}x{h}_{theme}.png"
                    page.screenshot(path=str(path), full_page=(w, h) == SIZES[0])
                    print(path)
                if args.states and theme == "light" and (w, h) == SIZES[0]:
                    states(page, args.out, args.wait)
                page.close()
        browser.close()
    for x in sorted(problems):
        print("PROBLEM", x)
    raise SystemExit(bool(problems))


if __name__ == "__main__":
    main()
