#!/usr/bin/env python3
"""Video 7: the dashboard and the phone next to each other, on the running demo (SIMULATION).

    python scripts/record_walkthrough.py --phone <simulator UDID> [--url http://localhost:3000]

Needs `make demo`, Playwright, Google Chrome, ffmpeg, Pillow, Flutter and a booted iOS simulator.
The ambulance is really sent from the app: the dashboard sets the simulation to double speed, the
app sees that and sends the ambulance, and the dashboard shows the green wave. Nothing is staged in
the editing; the two recordings are only put side by side with captions.
Writes presentation/video/7_panel_ve_telefon.mp4. The login comes from .env and is never printed.
"""

# ruff: noqa: E501  (captions and filter graphs)

from __future__ import annotations

import argparse
import atexit
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
W, H, TOP, WEB = 1920, 1080, 66, (1440, 900)
INK, SOFT, PAPER = (24, 28, 34), (96, 102, 110), (250, 250, 248)


def token(api: str, env_file: Path) -> str:
    """A short-lived operator token for the app."""
    users = next(ln.split("=", 1)[1] for ln in env_file.read_text("utf-8").splitlines()
                 if ln.startswith("AUTH_USERS="))  # fmt: skip
    user, password, _ = next(u.split(":") for u in users.split(";") if u.endswith(":operator"))
    req = urllib.request.Request(
        f"{api}/api/v1/auth/login", headers={"content-type": "application/json"},
        data=json.dumps({"username": user, "password": password}).encode())  # fmt: skip
    return json.load(urllib.request.urlopen(req, timeout=20))["access_token"]


def fresh_start(api: str, bearer: str) -> None:
    """Normal speed (double speed is the sign for the app) and a new simulation, warmed up: an
    ambulance left over from earlier would show a green wave that the phone did not cause."""
    head = {"content-type": "application/json", "authorization": f"Bearer {bearer}"}

    def call(path: str, body: dict | None = None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"{api}/api/v1/ai/{path}", data=data, headers=head)
        return json.load(urllib.request.urlopen(req, timeout=20))

    def elapsed() -> float | None:
        return (((call("metrics") or {}).get("latest") or {}).get("network") or {}).get("elapsed_s")

    old = elapsed()
    call("control", {"command": "set_speed", "speed": 1})
    call("control", {"command": "reset"})
    for _ in range(300):
        now = elapsed()
        if now is not None and now >= 30 and (old is None or now < old):
            return
        time.sleep(1)
    raise SystemExit("the simulation did not start again within 5 minutes")


class Phone:
    """`flutter drive` in the background; `wait_for` follows what the app prints."""

    def __init__(self, udid: str, defines: Path, project: Path, log: Path) -> None:
        self.log = log
        self.out = log.open("w", encoding="utf-8")
        self.p = subprocess.Popen(
            ["flutter", "drive", "-d", udid, "--driver=test_driver/integration_test.dart",
             "--target=integration_test/ambulance_video_test.dart",
             f"--dart-define-from-file={defines}"],
            cwd=project, stdout=self.out, stderr=subprocess.STDOUT)  # fmt: skip

    def wait_for(self, text: str, seconds: float, page=None) -> float:
        end = time.time() + seconds
        while time.time() < end:
            if text in self.log.read_text("utf-8", errors="replace"):
                return time.time()
            if self.p.poll() is not None:
                break
            page.wait_for_timeout(250) if page else time.sleep(0.5)
        raise SystemExit(f"the app never printed {text!r}; see {self.log}")


def walk(page, phone: Phone, captions: list[tuple[float, str]]) -> None:
    def say(text: str, seconds: float = 0) -> None:
        captions.append((time.time(), text))
        page.wait_for_timeout(1000 * seconds)

    def tab(name: str) -> None:
        page.click(f"#tab-{name}")
        page.wait_for_timeout(600)

    tab("overview")
    say("Genel bakış: sorun, neden, denenen çözümler ve öneri.", 7)
    tab("replay")
    page.locator(".map-tools button").first.click()
    say("Önce ve sonra: aynı araçlar, solda bugünkü planlar, sağda uyarlamalı kontrol.", 9)
    tab("live")
    say("Canlı simülasyon. Hız ×2 yapılıyor.", 2)
    page.get_by_role("button", name="×2").click()
    say("Ambulans telefondan gönderiliyor.")
    phone.wait_for("PHONE SENT", 60, page)
    phone.wait_for("PHONE WAVE", 120, page)
    page.locator(".eta-time").first.scroll_into_view_if_needed()
    say("Yeşil dalga panelde ve telefonda aynı anda görünüyor.", 14)
    tab("camera")
    say("Gerçek kamera kaydından sayımlar. Kamera ışıkları yönetmez.", 7)
    tab("results")
    say("Sonuçlar: hedefler, güven aralıkları ve tutmayan hedefler.", 7)
    page.locator(
        "select[aria-label='Pilot area'], select[aria-label='Pilot alan']"
    ).first.select_option(index=1)
    page.wait_for_timeout(1500)
    page.locator(".map-tools button").first.click()
    say("Başka bir pilot alan: kayıtlı simülasyon, canlı değil.", 8)


def caption_png(text: str, path: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    base = "/System/Library/Fonts/Supplemental/Arial{}.ttf"
    bold = lambda n: ImageFont.truetype(base.format(" Bold"), n)  # noqa: E731
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, TOP - 1), fill=(*PAPER, 255))
    d.rectangle((0, TOP + WEB[1], W, H), fill=(*PAPER, 255))
    d.text((30, TOP / 2), "Panel ve telefon, çalışan demo", font=bold(32), fill=INK, anchor="lm")
    d.text((W / 2, TOP + WEB[1] + 42), text, font=bold(31), fill=INK, anchor="mm")
    d.text((W / 2, H - 26), "SİMÜLASYON, gerçek ışıklara komut gitmez · ekran kaydı, `make demo` · "
           "Harita: © OpenStreetMap katkıcıları",
           font=ImageFont.truetype(base.format(""), 20), fill=SOFT, anchor="mm")  # fmt: skip
    img.save(path)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--phone", required=True, help="UDID of a booted iOS simulator")
    ap.add_argument("--url", default="http://localhost:3000")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--mobile", type=Path, default=ROOT / "mobile", help="app folder to build from")
    ap.add_argument("--env-file", type=Path, default=ROOT / ".env")
    ap.add_argument("--out", type=Path,
                    default=ROOT / "presentation" / "video" / "7_panel_ve_telefon.mp4")  # fmt: skip
    args = ap.parse_args()
    import PIL  # noqa: F401  (fail before the recording, not after it)
    from playwright.sync_api import sync_playwright
    from screenshots import login_of

    user, password = login_of(args.env_file)
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        os.chmod(tmp, 0o700)
        defines = tmp / "defines.json"
        bearer = token(args.api, args.env_file)
        fresh_start(args.api, bearer)
        defines.write_text(json.dumps({"SIGN_IN": "backend", "API_URL": args.api,
                                       "DEMO_TOKEN": bearer}))  # fmt: skip
        phone = Phone(args.phone, defines, args.mobile, tmp / "phone.log")
        phone.wait_for("PHONE READY", 900)
        cam = subprocess.Popen(["xcrun", "simctl", "io", args.phone, "recordVideo", "--codec=h264",
                                "--force", str(tmp / "phone.mov")], stderr=subprocess.PIPE, text=True)  # fmt: skip
        while "started" not in cam.stderr.readline():
            pass
        atexit.register(lambda: cam.poll() is None and cam.send_signal(2))  # also after an error
        t_phone = time.time()
        captions: list[tuple[float, str]] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            size = {"width": WEB[0], "height": WEB[1]}
            login = browser.new_context(viewport=size)  # signed in before the recording starts
            page = login.new_page()
            page.goto(args.url)
            page.evaluate("localStorage.setItem('lang', 'tr')")
            page.reload()
            page.fill("input[autocomplete=username], input[name=username]", user)
            page.fill("input[type=password]", password)
            page.click("button[type=submit]")
            page.wait_for_selector("nav.tabs", timeout=30000)
            storage = login.storage_state()
            session = page.evaluate("JSON.stringify(sessionStorage)")
            ctx = browser.new_context(viewport=size, storage_state=storage,
                                      record_video_dir=str(tmp / "web"), record_video_size=size)  # fmt: skip
            ctx.add_init_script(
                f"for (const [k, v] of Object.entries({session})) sessionStorage.setItem(k, v)"
            )
            t_web = time.time()
            page = ctx.new_page()
            page.goto(args.url)
            page.wait_for_selector("nav.tabs", timeout=30000)
            page.wait_for_timeout(2500)
            walk(page, phone, captions)
            t_end = time.time()
            video = page.video
            ctx.close()
            web = Path(video.path())
            browser.close()
        cam.send_signal(2)
        cam.wait(30)
        phone.p.wait(180)
        start = captions[0][0]
        inputs = ["-ss", f"{start - t_web:.2f}", "-i", str(web),
                  "-ss", f"{start - t_phone:.2f}", "-i", str(tmp / "phone.mov")]  # fmt: skip
        graph = [f"color=0x{bytes(PAPER).hex()}:s={W}x{H}:r=30:d={t_end - start:.2f}[bg]",
                 "[0:v]fps=30,setpts=PTS-STARTPTS[w]",
                 f"[1:v]fps=30,setpts=PTS-STARTPTS,scale=-2:{WEB[1]}[p]",
                 f"[bg][w]overlay=0:{TOP}[a]", f"[a][p]overlay={WEB[0]}+(W-{WEB[0]}-w)/2:{TOP}[v0]"]  # fmt: skip
        for i, (t, text) in enumerate(captions):
            caption_png(text, tmp / f"c{i}.png")
            inputs += ["-i", str(tmp / f"c{i}.png")]
            end = captions[i + 1][0] if i + 1 < len(captions) else t_end + 1
            graph.append(
                f"[v{i}][{i + 2}:v]overlay=enable='between(t,{t - start:.2f},{end - start:.2f})'[v{i + 1}]"
            )
        args.out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex",
                        ";".join(graph), "-map", f"[v{len(captions)}]", "-t", f"{t_end - start:.2f}",
                        "-c:v", "libx264", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags",
                        "+faststart", str(args.out)], check=True)  # fmt: skip
        print(f"written {args.out} ({t_end - start:.0f} s)")


if __name__ == "__main__":
    main()
