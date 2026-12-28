"""http://127.0.0.1:8090 for the fleet: a grid of every camera, a detail view, a status bar.

Developer tool, local only (127.0.0.1): the pictures show people and number plates. Pictures
exist only in memory; tiles are downscaled and cached per picture. Filters and paging keep the
page light with 60+ cameras.

    /                       grid (?state=ONLINE&mode=snapshot&q=konak&roi=1&page=2)
    /camera/<id>            detail: full-size annotated picture, lanes, timing
    /tile/<id>.jpg          downscaled annotated picture
    /frame/<id>.jpg         full-size annotated picture
    /fleet, /health         JSON (the same report)
"""

from __future__ import annotations

import asyncio
import html
import json
import math
from urllib.parse import parse_qs, quote, urlsplit

import cv2

from .server import Preview

PAGE_SIZE = 24
STATES = ("ONLINE", "DEGRADED", "STARTING", "BACKOFF", "OFFLINE", "FROZEN")


def _encode(image, quality: int = 75) -> bytes:
    ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, quality])
    return jpeg.tobytes() if ok else b""


def _age(seconds) -> str:
    if seconds is None:
        return "never"
    if seconds < 90:
        return f"{seconds:.0f} s"
    return f"{seconds / 60:.0f} min"


def select(cameras: list[dict], query: dict[str, str]) -> list[dict]:
    """Filter the report's cameras by state, mode, ROI and a name/id search."""
    out = cameras
    if state := query.get("state"):
        out = [c for c in out if c["state"] == state]
    if mode := query.get("mode"):
        out = [c for c in out if c["mode"] == mode]
    if query.get("roi") in ("1", "0"):
        out = [c for c in out if c["has_roi"] == (query["roi"] == "1")]
    if q := query.get("q", "").strip().lower():
        out = [c for c in out if q in c["camera_id"] or q in c["name"].lower()]
    return sorted(out, key=lambda c: (c["state"] not in ("ONLINE", "DEGRADED"), c["camera_id"]))


class FleetPreview(Preview):
    def __init__(self, pipeline, settings) -> None:
        super().__init__(pipeline, settings)
        self._tiles: dict[str, tuple[int, bytes]] = {}

    async def _route(self, path: str) -> tuple[str, str, bytes]:
        parts = urlsplit(path)
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        route = parts.path
        if route in ("/fleet", "/health"):
            body = json.dumps(self.pipeline.health_report(), indent=2, ensure_ascii=False)
            return "200 OK", "application/json; charset=utf-8", body.encode()
        if route.startswith("/tile/") and route.endswith(".jpg"):
            return await self._picture(route[6:-4], tile=True)
        if route.startswith("/frame/") and route.endswith(".jpg"):
            return await self._picture(route[7:-4], tile=False)
        if route.startswith("/camera/"):
            cid = route[8:]
            if cid not in self.pipeline.health:
                return "404 Not Found", "text/plain", b"unknown camera\n"
            return "200 OK", "text/html; charset=utf-8", self.detail(cid).encode()
        if route == "/":
            return "200 OK", "text/html; charset=utf-8", self.grid(query).encode()
        return "404 Not Found", "text/plain", b"not found\n"

    async def _picture(self, camera_id: str, tile: bool) -> tuple[str, str, bytes]:
        latest = self.pipeline.latest.get(camera_id)
        if latest is None:
            return "404 Not Found", "text/plain", b"no picture yet\n"
        if tile:
            cached = self._tiles.get(camera_id)
            if cached and cached[0] == latest.frame.seq:
                return "200 OK", "image/jpeg", cached[1]
        width = self.settings.tile_width if tile else None
        image = await asyncio.to_thread(self.pipeline.annotated, camera_id, width)
        jpeg = await asyncio.to_thread(_encode, image, 70 if tile else 85)
        if tile:
            self._tiles[camera_id] = (latest.frame.seq, jpeg)
        return "200 OK", "image/jpeg", jpeg

    # ---- pages ----------------------------------------------------------------------------
    def status_bar(self, report: dict) -> str:
        f = report["fleet"]
        rot = f["rotation"]
        guard = f["guard"]
        guard_text = (
            "armed" if guard == "armed" else f'<b class="bad">STOPPED: {html.escape(guard)}</b>'
        )
        recent = ", ".join(f["guard_recent_failures"]) or "none"
        kill = f["kill_switch"]
        return (
            '<div class="bar">'
            f"<span>budget <b>{f['connections_open']}/{f['budget']}</b> in use "
            f"(max {f['connections_max']}, {f['connections_total']} opened)</span>"
            f"<span>{'shared stream slot' if f['shared_stream'] else 'dedicated stream slot'}"
            f", {f['workers']} snapshot worker(s)</span>"
            f"<span>queue: {f['queue_due']} due, {report['bursts_waiting']} bursts waiting"
            f"{', paused ' + str(f['paused_for_s']) + ' s' if f['paused_for_s'] else ''}</span>"
            f"<span>refresh median {rot['achieved_interval_s_median'] or '–'} s, "
            f"{rot['on_probation']} on probation</span>"
            f"<span>server-drop guard: {guard_text} (recent: {html.escape(recent)}; "
            f"camera faults {f['camera_faults_in_window']})</span>"
            f"<span>kill switch: <b class=\"{'bad' if kill == 'pulled' else ''}\">{kill}</b></span>"
            f"<span>inference p50 {report['inference_ms_p50']} ms, p95 "
            f"{report['inference_ms_p95']} ms, {report['analysed']} pictures</span>"
            "</div>"
        )

    def grid(self, query: dict[str, str]) -> str:
        report = self.pipeline.health_report()
        chosen = select(report["cameras"], query)
        pages = max(1, math.ceil(len(chosen) / PAGE_SIZE))
        try:
            page = min(max(1, int(query.get("page", "1"))), pages)
        except ValueError:
            page = 1
        shown = chosen[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        cards = "".join(self._card(c) for c in shown)
        options = lambda values, key: "".join(  # noqa: E731
            f'<option value="{v}"{" selected" if query.get(key) == v else ""}>{v or "all"}</option>'
            for v in ("", *values)
        )
        q = html.escape(query.get("q", ""))
        keep = {k: v for k, v in query.items() if k != "page"}
        link = lambda p: "/?" + "&".join(  # noqa: E731
            f"{k}={quote(v)}" for k, v in {**keep, "page": str(p)}.items()
        )
        nav = " ".join(
            f'<a href="{link(p)}"{" class=on" if p == page else ""}>{p}</a>'
            for p in range(1, pages + 1)
        )
        form = (
            '<form class="filters" method="get" action="/">'
            f'state <select name="state">{options(STATES, "state")}</select> '
            f'mode <select name="mode">{options(("stream", "snapshot"), "mode")}</select> '
            f'ROI <select name="roi">{options(("1", "0"), "roi")}</select> '
            f'<input name="q" value="{q}" placeholder="name or id"> <button>filter</button>'
            f" <span>{len(chosen)} of {len(report['cameras'])} cameras · page {page}/{pages}</span>"
            "</form>"
        )
        body = (
            f"{self.status_bar(report)}{form}<div class='grid'>{cards}</div>"
            f"<p class='nav'>{nav}</p>"
        )
        return PAGE.format(refresh=self.settings.refresh_s, title="fleet", body=body)

    def _card(self, c: dict) -> str:
        cid = html.escape(c["camera_id"])
        has_picture = c["camera_id"] in self.pipeline.latest
        seq = self.pipeline.latest[c["camera_id"]].frame.seq if has_picture else 0
        picture = (
            f'<img loading="lazy" src="/tile/{cid}.jpg?v={seq}" alt="{cid}">'
            if has_picture
            else '<div class="nopic">no picture yet</div>'
        )
        tone = (
            "ok"
            if c["state"] == "ONLINE"
            else "warn" if c["state"] in ("DEGRADED", "STARTING") else "bad"
        )
        vehicles = "–" if c["vehicles"] is None else c["vehicles"]
        stopped = "n/a" if c["stopped"] is None else c["stopped"]
        expected = c["expected_interval_s"]
        return (
            f'<a class="card" href="/camera/{cid}">{picture}'
            f'<div class="meta"><b>{html.escape(c["name"])}</b><br>'
            f'<span class="{tone}">{c["state"]}</span> · {c["mode"]}'
            f"{' · probation' if c['probation'] else ''}<br>"
            f"refreshed {_age(c['refresh_age_s'])} ago · every ~{_age(expected)}"
            f" (got {_age(c['achieved_interval_s'])})<br>"
            f"vehicles {vehicles} · stopped {stopped}{' · ROI' if c['has_roi'] else ''}"
            "</div></a>"
        )

    def detail(self, camera_id: str) -> str:
        report = self.pipeline.health_report()
        c = next(x for x in report["cameras"] if x["camera_id"] == camera_id)
        rows = "".join(
            f"<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>"
            for k, v in c.items()
            if k != "lanes"
        )
        lanes = c["lanes"] or []
        lane_rows = "".join(
            "<tr>"
            + "".join(
                f"<td>{html.escape(str(lane.get(k)))}</td>"
                for k in ("id", "approach", "count", "stopped", "queue_m", "queue_method")
            )
            + "</tr>"
            for lane in lanes
        )
        lane_table = (
            "<table><tr><th>lane</th><th>approach</th><th>vehicles</th><th>stopped</th>"
            f"<th>queue m</th><th>method</th></tr>{lane_rows}</table>"
            if lanes
            else "<p>No lanes (whole-picture counts only, <code>lanes: []</code>).</p>"
        )
        seq = self.pipeline.latest[camera_id].frame.seq if camera_id in self.pipeline.latest else 0
        cid = html.escape(camera_id)
        body = (
            f"{self.status_bar(report)}<p><a href='/'>&larr; all cameras</a></p>"
            f"<h3>{html.escape(c['name'])} <small>({cid})</small></h3>"
            f"<img class='full' src='/frame/{cid}.jpg?v={seq}' alt='{cid}'>"
            f"{lane_table}<table>{rows}</table>"
        )
        return PAGE.format(refresh=self.settings.refresh_s, title=cid, body=body)


PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="{refresh}"><title>corridor_edge {title}</title>
<style>body{{font:14px sans-serif;margin:12px;background:#111;color:#eee}}
a{{color:#8cf}}.bar{{display:flex;flex-wrap:wrap;gap:6px 18px;padding:8px;background:#1d2229;
border:1px solid #333;margin-bottom:8px}}.bad{{color:#ff7b72}}.ok{{color:#56d364}}
.warn{{color:#e3b341}}.filters{{margin:6px 0}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:8px}}
.card{{display:block;background:#1b1b1b;border:1px solid #333;color:#eee;text-decoration:none}}
.card img,.nopic{{width:100%;aspect-ratio:16/10;object-fit:cover;background:#333;display:block}}
.nopic{{display:flex;align-items:center;justify-content:center;color:#999}}
.meta{{padding:6px;line-height:1.4}}.nav a{{margin-right:6px}}.nav a.on{{font-weight:bold}}
img.full{{max-width:100%}}table{{border-collapse:collapse;margin:8px 0}}
td,th{{border:1px solid #444;padding:3px 8px;text-align:left}}</style></head><body>
<h3>corridor_edge fleet preview <small>(local only, developer tool)</small></h3>{body}
</body></html>"""
