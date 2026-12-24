"""Presentation videos of the twin with Turkish captions (SIMULATION, stated on every frame).

    CORRIDOR_TWIN=izmir_twin_v3 python -m corridor_ai.reporting.evidence_videos \
        --only jam before_after ambulance --package s1_acyclic

One run per side on a tuning seed: an illustration. The proof is the evaluation on the held-out
seeds, and the last caption of each video says so.
"""

# ruff: noqa: E501  (captions)

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from corridor_ai.common.paths import REPO_ROOT
from corridor_ai.common.registry import active_twin
from corridor_ai.reporting import closeup as C

OUT = REPO_ROOT / "presentation" / "video"
CACHE = REPO_ROOT / "_local" / "evidence" / "recordings"
OSM = REPO_ROOT / "data" / "raw" / "osm" / "buildings" / "alsancak.json"
W, H, TOP, BOTTOM, FPS = 1920, 1080, 92, 128, 30
INK, PAPER, SOFT = (24, 28, 34), (250, 250, 248), (96, 102, 110)
NAMES = {"b0": "Bugünkü planlar (varsayım)", "b1": "Yeniden ayarlanmış sabit planlar",
         "s1_acyclic": "Uyarlamalı kontrol (max-pressure)"}  # fmt: skip
PILOTS = {"alsancak_station": "Alsancak Garı", "basmane": "Basmane", "cankaya": "Çankaya"}


def name(strategy: str) -> str:
    return NAMES.get(strategy, strategy)


def pilot_views(net, topo, pilots: list[str], half: tuple[float, float]) -> dict[str, dict]:
    """A box around each junction; the queue is measured on every approach with a name."""
    out = {}
    for p in pilots:
        lights = {m.in_lane.rsplit("_", 1)[0] for m in topo.lights[p].movements}
        ends = [net.getEdge(e).getToNode().getCoord() for e in lights]
        x, y = np.mean(ends, axis=0)
        best = sorted(lights, key=lambda e: (-net.getEdge(e).getLaneNumber(), e))
        named: dict[str, str] = {}
        for e in best:
            street = net.getEdge(e).getName()
            if street and street in named:  # the same street from the other side
                street = f"{street} (karşı yön)"
            if street:
                named.setdefault(street, e)
        out[p] = {"box": [x - half[0], y - half[1], x + half[0], y + half[1]],
                  "queues": named}  # fmt: skip
    return out


def load_net():
    from corridor_ai.common.registry import load_fixture
    from corridor_ai.congestion.evaluate import sumo_net
    from corridor_ai.control.topology import load_topology

    fx = load_fixture(f"{active_twin()}_pm_peak_100")
    return sumo_net(str(fx.net)), load_topology(str(fx.net)), fx


def recording(key: str, **kw: Any) -> dict[str, Any]:
    """Recorded once; a changed twin or window has another key."""
    path = CACHE / active_twin() / f"{key}.pkl"
    if not path.exists():
        C.save(C.record(**kw), path)
    return C.load(path)


def _job(args: tuple[str, dict]) -> dict[str, Any]:
    return recording(args[0], **args[1])


def record_all(jobs: list[tuple[str, dict]]) -> list[dict[str, Any]]:
    from multiprocessing import get_context

    with ProcessPoolExecutor(3, mp_context=get_context("spawn"), max_tasks_per_child=1) as ex:
        return list(ex.map(_job, jobs))


class Page:
    """The frame around the pictures: title, clock, captions and the source line."""

    def __init__(self, title: str, source: str, captions: list[tuple[float, str]],
                 total_s: float) -> None:  # fmt: skip
        self.title, self.source, self.captions, self.total = title, source, captions, total_s
        self.font = C.fonts()

    def compose(self, t: float, clock: str, panels: list[tuple[np.ndarray, str, list[str]]]):
        """`panels`: (picture, heading, lines of numbers), side by side."""
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (W, H), PAPER)
        d = ImageDraw.Draw(img, "RGBA")
        d.text((36, TOP / 2), self.title, font=self.font(36, True), fill=INK, anchor="lm")
        d.text((W - 36, TOP / 2), clock, font=self.font(28), fill=SOFT, anchor="rm")
        x = 0
        for pic, heading, lines in panels:
            img.paste(Image.fromarray(pic), (x, TOP))
            w = pic.shape[1]
            hf, lf = self.font(27, True), self.font(25)
            wide = max([d.textlength(heading, font=hf)]
                       + [d.textlength(s, font=lf) for s in lines])  # fmt: skip
            d.rounded_rectangle((x + 20, TOP + 18, x + 52 + wide, TOP + 66 + 36 * len(lines)), 10,
                                fill=(255, 255, 255, 232))  # fmt: skip
            d.text((x + 36, TOP + 42), heading, font=hf, fill=INK, anchor="lm")
            for i, s in enumerate(lines):
                d.text((x + 36, TOP + 80 + 36 * i), s, font=lf, fill=INK, anchor="lm")
            x += w + 10
        text = next((s for start, s in reversed(self.captions) if t >= start), "")
        d.text((W / 2, H - BOTTOM + 44), text, font=self.font(31, True), fill=INK, anchor="mm")
        d.text((W / 2, H - 26), self.source, font=self.font(20), fill=SOFT, anchor="mm")
        return np.asarray(img)


def source(rec: dict[str, Any], speed: int) -> str:
    return (f"SİMÜLASYON, saha sonucu değildir · SUMO dijital ikizi {rec['twin']}, "
            f"{rec['scenario']}, tohum {rec['seed']} · {speed}× hız · "
            "Harita: © OpenStreetMap katkıcıları")  # fmt: skip


@lru_cache(maxsize=8)
def _meta(twin: str, scenario: str) -> dict[str, Any]:
    from corridor_ai.congestion.evaluate import scenario_meta

    return scenario_meta(scenario)  # of the active twin, hence the first argument


def wall_clock(rec: dict[str, Any], i: int) -> str:
    """The clock of the scenario: its hour starts when the warm-up ends."""
    meta = _meta(active_twin(), rec["scenario"])
    h, m = map(int, meta["clock"][0].split(":"))
    s = rec["clock"][min(i, len(rec["clock"]) - 1)] + h * 3600 + m * 60 - int(meta["warmup_s"])
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def metres(v: float) -> str:
    return f"{v / 1000:.1f} km".replace(".", ",") if v >= 1000 else f"{v:.0f} m"


def play(rec: dict[str, Any], speed: int, seconds: float):
    """(video time, recorded second, fraction towards the next one) per frame."""
    n = len(rec["clock"])
    for k in range(int(seconds * FPS)):
        s = k * speed / FPS
        i = int(s)
        if i + 1 >= n:
            return
        yield k / FPS, i, s - i


def longest(*views: dict[str, Any]) -> list[str]:
    """The two approaches with the longest queue in the recording (in any of the runs)."""
    best = {k: max(max(v["queues"][k]) for v in views) for k in views[0]["queues"]}
    return sorted(best, key=lambda k: -best[k])[:2]


def queue_lines(view: dict[str, Any], i: int, names: list[str]) -> list[str]:
    return [f"{k}: kuyruk {metres(view['queues'][k][i])}, "
            f"en uzun {metres(max(view['queues'][k][: i + 1]))}" for k in names]  # fmt: skip


def jam(package: str, seed: int) -> Path:
    """The evening jam at Alsancak Station under today's plans, close up."""
    net, topo, _ = load_net()
    view = pilot_views(net, topo, ["alsancak_station"], (145, 65))
    speed, secs = 6, 60
    [r] = record_all([("jam_b0", dict(scenario="pm_peak_100", strategy="b0", seed=seed,
                       begin_s=1800, window_s=speed * secs + 2, views=view))])  # fmt: skip
    size = (W, H - TOP - BOTTOM)
    scene, v = C.Scene(net, r["boxes"]["alsancak_station"], size, OSM), r["views"]["alsancak_station"]  # fmt: skip
    page = Page("Akşam aşırı yükü: Alsancak Garı", source(r, speed), [
        (0, "Akşam aşırı yükü, bugünkü planlar. Her şekil simülasyondaki bir araç."),
        (12, "Yeşil yanıyor ama öndeki sokak dolu: araçlar kavşağı geçemiyor."),
        (27, "Dur-kalk dalgası geriye doğru ilerliyor; fren lambaları bunu gösterir."),
        (43, "Kuyruk uzunluğu dur çizgisinden son duran araca kadar ölçülür."),
    ], secs)  # fmt: skip
    film = C.Film(OUT / "1_alsancak_aksam_sikisikligi.mp4")
    for t, i, f in play(r, speed, secs):
        pic = scene.frame(v["frames"][i], v["frames"][i + 1], f, v["signals"][i])
        film.add(page.compose(t, wall_clock(r, i), [
            (pic, name("b0"), [f"Ağdaki araç: {r['vehicles'][i]:,}".replace(",", "."),
                               *queue_lines(v, i, longest(v))])]))  # fmt: skip
    return film.close()


def split_screen(film, net, recs, view: str, speed: int, first: int, secs: float, title: str, caps,
                 osm: Path | None = OSM) -> None:  # fmt: skip
    """The same view of two runs next to each other, from the recorded second `first` on."""
    scenes = C.Scene(net, recs[0]["boxes"][view], ((W - 10) // 2, H - TOP - BOTTOM), osm)
    page = Page(title, source(recs[0], speed), caps, secs)
    for k in range(int(secs * FPS)):
        s = first + k * speed / FPS
        i, f = int(s), s - int(s)
        if i + 1 >= len(recs[0]["clock"]):
            break
        panels = []
        for r in recs:
            v = r["views"][view]
            if view == "net":
                pic = scenes.dots(v["frames"][i], v["frames"][i + 1], f)
                a = v["frames"][i]
                lines = [f"Ağdaki araç: {r['vehicles'][i]:,}".replace(",", "."),
                         f"Duran (bu haritada): {int((a[:, 6] < 5 / 3.6).sum())}"]  # fmt: skip
            else:
                pic = scenes.frame(v["frames"][i], v["frames"][i + 1], f, v["signals"][i])
                lines = queue_lines(v, i, longest(*(q["views"][view] for q in recs)))
            panels.append((pic, name(r["strategy"]), lines))
        film.add(page.compose(k / FPS, wall_clock(recs[0], i), panels))


def before_after(package: str, seed: int) -> Path:
    """The same traffic under today's plans and under the package: whole network, then three
    junctions close up."""
    net, topo, fx = load_net()
    pts = np.array([p for r in fx.corridor_routes.values() for e in r
                    for p in net.getEdge(e).getShape()])  # fmt: skip
    (x0, y0), (x1, y1) = pts.min(0) - 250, pts.max(0) + 250
    views = {"net": {"box": [float(x0), float(y0), float(x1), float(y1)]},
             **pilot_views(net, topo, list(PILOTS), (75, 67))}  # fmt: skip
    fast, slow, part = 60, 6, 24
    window = fast * part + 4
    kw = dict(scenario="pm_peak_100", seed=seed, window_s=window, views=views, begin_s=1200)
    recs = record_all([(f"ba_{s}", dict(strategy=s, **kw)) for s in ("b0", package)])
    film = C.Film(OUT / "2_once_sonra.mp4")

    split_screen(film, net, recs, "net", fast, 0, part, "Önce ve sonra: aynı trafik, iki yönetim", [
        (0, "Aynı araçlar, aynı tohum. Kırmızı: duran, sarı: 20 km/sa altı, mavi: akan."),
        (12, "Tek koşu bir örnektir; kanıt, ayrılmış tohumlardaki karşılaştırmadır.")])  # fmt: skip
    for p, label in PILOTS.items():
        split_screen(film, net, recs, p, slow, window - slow * 14 - 2, 14, f"Yakından: {label}", [
            (0, f"{label}: aynı dakika, solda bugünkü planlar, sağda uyarlamalı kontrol."),
            (7, "Kazanan da kaybeden de var: yan sokaklar uyarlamalı kontrolde daha çok bekler.")])  # fmt: skip
    return film.close()


def ambulance(package: str, seed: int) -> Path:
    """The same ambulance with and without the green wave; the camera follows it."""
    from corridor_ai.congestion.evaluate import portfolio

    net, _, fx = load_net()
    pts = np.array([p for e in fx.corridor_edges for p in net.getEdge(e).getShape()])
    (x0, y0), (x1, y1) = pts.min(0) - 200, pts.max(0) + 200
    views = {"net": {"box": [float(x0), float(y0), float(x1), float(y1)]}}
    gw = portfolio()["green_wave"]
    kw = dict(scenario="pm_peak_100", strategy="b0", seed=seed, window_s=1500, views=views, begin_s=1200)  # fmt: skip
    recs = record_all([(f"ev_{v}", dict(ev=gw[v], **kw)) for v in ("none", "wave")])
    # the first ambulance that both runs see depart inside the window and arrive under the wave
    tracks = []
    for r in recs:
        tr: dict[float, list] = {}
        for i, evs in enumerate(r["ev"]):
            for _, x, y, age in evs:
                tr.setdefault(round(r["clock"][i] - age), []).append((i, x, y, age))
        tracks.append(tr)
    both = [d for d in tracks[0] if d in tracks[1] and tracks[0][d][0][3] <= 2]
    if not both:
        raise RuntimeError("no ambulance departs in the recorded window in both runs")
    dep = both[0]
    speed = 10
    half = ((W - 10) // 2, H - TOP - BOTTOM)
    long = max(len(t[dep]) for t in tracks)
    secs = min(long / speed + 4, 75)
    film = C.Film(OUT / "3_ambulans_yesil_dalga.mp4")
    page = Page("Ambulans: yeşil dalga olmadan ve yeşil dalgayla", source(recs[0], speed), [
        (0, "Aynı ambulans, aynı trafik: Konak Pier'den Alsancak Garı'na."),
        (10, "Sağda ışıklar ambulanstan önce boşaltılıyor ve sırayla yeşile dönüyor."),
        (24, "Güvenlik kuralları değişmez: en az 10 s yeşil, 3 s sarı, 1 s tüm-kırmızı."),
        (40, "Tek koşu bir örnektir; ortalama kazanç sonuç raporundadır."),
    ], secs)  # fmt: skip
    maps = C.Scene(net, views["net"]["box"], (270, 380), None)
    start = tracks[0][dep][0][0]
    follow: list[dict] = [{}, {}]
    for k in range(int(secs * FPS)):
        s = k * speed / FPS
        i, f = start + int(s), s - int(s)
        panels = []
        for side, (r, tr) in enumerate(zip(recs, tracks, strict=True)):
            t = tr[dep]
            j = min(int(s), len(t) - 1)
            _, x, y, age = t[j]
            if j + 1 < len(t):
                x, y = x + f * (t[j + 1][1] - x), y + f * (t[j + 1][2] - y)
            fr = r["views"]["net"]["frames"]
            i2 = min(i, len(fr) - 2)
            pic = _tile(net, follow[side], x, y, half, fr[i2], fr[i2 + 1], f,
                        r["views"]["net"]["signals"][i2])  # fmt: skip
            mini = maps.dots(fr[i2][fr[i2][:, 4] >= 4][:0], None, 0.0)
            _marker(mini, maps, x, y)
            pic[-392:-12, -282:-12] = mini
            arrived = j == len(t) - 1 and len(t) < len(fr) - start - 1
            lines = [
                f"Yolda: {int(age) // 60}:{int(age) % 60:02d}" + (" · VARDI" if arrived else "")
            ]
            panels.append((pic, "Yeşil dalga yok" if side == 0 else "Yeşil dalga var", lines))
        film.add(page.compose(k / FPS, wall_clock(recs[0], i), panels))
    return film.close()


def _tile(net, cache: dict, x, y, size, now, nxt, f, signals) -> np.ndarray:
    """A 150 m wide view that follows a vehicle; the background is redrawn every 60 m."""
    cx, cy = round(x / 60) * 60, round(y / 60) * 60
    if (cx, cy) not in cache:
        cache.clear()
        w, h = 260, 260 * size[1] / size[0]
        big = (int(size[0] * 1.6), int(size[1] * 1.6))
        cache[cx, cy] = C.Scene(net, [cx - w * 0.8 / 1, cy - h * 0.8, cx + w * 0.8, cy + h * 0.8],
                                big, OSM)  # fmt: skip
    scene = cache[cx, cy]
    m = 1.0 / scene.k * max(scene.size)
    near = (abs(now[:, 1] - cx) < m) & (abs(now[:, 2] - cy) < m)
    pic = scene.frame(now[near], nxt, f, signals)
    px, py = scene.px((x, y))[0]
    x0 = int(np.clip(px - size[0] / 2, 0, scene.size[0] - size[0]))
    y0 = int(np.clip(py - size[1] / 2, 0, scene.size[1] - size[1]))
    return pic[y0 : y0 + size[1], x0 : x0 + size[0]].copy()


def _marker(img: np.ndarray, scene: C.Scene, x: float, y: float) -> None:
    import cv2

    p = scene.px((x, y))[0]
    cv2.circle(img, (int(p[0]), int(p[1])), 9, (220, 30, 30), -1, cv2.LINE_AA)
    cv2.rectangle(img, (0, 0), (img.shape[1] - 1, img.shape[0] - 1), (150, 154, 160), 2)


# area -> (title, junction of the close-up, its name)
AREAS = {
    "izmir_pilot_b": ("Pilot B: Yeşilyurt – Köstence Köprüsü", "eski_izmir", "Eski İzmir Cd."),
    "izmir_pilot_a": ("Pilot A: Konak güneybatı", "mithatpasa_konak", "Mithatpaşa Cd."),
}
AREA_CAPTIONS = {
    "izmir_pilot_b": "Uyarlamalı kontrol bu alanda kuyrukları kısaltıyor.",
    "izmir_pilot_a": "Uyarlamalı kontrol bu alanda daha kötü: harita kenarında biriken araçları göremiyor.",
}


def areas(package: str, seed: int) -> Path:
    """Both further pilot areas: the whole network, then one junction close up."""
    film = C.Film(OUT / "6_pilot_alanlar.mp4")
    before = os.environ.get("CORRIDOR_TWIN")
    fast, slow, part, near = 40, 6, 18, 12
    window = fast * part + 4
    try:
        for twin, (title, junction, label) in AREAS.items():
            os.environ["CORRIDOR_TWIN"] = twin  # read by this process and the recorders
            net, topo, _ = load_net()
            x0, y0, x1, y1 = net.getBBoxXY()[0] + net.getBBoxXY()[1]
            views = {"net": {"box": [x0, y0, x1, y1]},
                     **pilot_views(net, topo, [junction], (75, 67))}  # fmt: skip
            kw = dict(scenario="am_peak_100", seed=seed, window_s=window, views=views, begin_s=1200)
            recs = record_all([(f"area_{s}", dict(strategy=s, **kw)) for s in ("b0", package)])
            split_screen(film, net, recs, "net", fast, 0, part, title, [
                (0, "Kayıtlı simülasyon, sabah zirvesi. Trafik büyük ölçüde varsayım."),
                (8, AREA_CAPTIONS[twin])], None)  # fmt: skip
            split_screen(film, net, recs, junction, slow, window - slow * near - 2, near,
                         f"{title}, yakından: {label}", [
                (0, "Aynı dakika: solda sabit planlar, sağda uyarlamalı kontrol."),
                (6, "Tek koşu bir örnektir; karşılaştırma 12 ayrılmış tohumdadır.")], None)  # fmt: skip
    finally:
        if before is None:
            os.environ.pop("CORRIDOR_TWIN", None)
        else:
            os.environ["CORRIDOR_TWIN"] = before
    return film.close()


def real_vs_simulated(clip: Path, scenario: str, seed: int) -> Path:
    """The Tekel camera next to the same streets in the twin (LOCAL ONLY: it shows the camera).

    `clip`: an output of edge/scripts/camera_video.py at real speed, already blurred. `scenario`: the
    camera-calibrated scenario of the same recording."""
    import json

    import cv2

    from corridor_ai.congestion.evaluate import sumo_net

    cal = json.loads((REPO_ROOT / "simulation" / "scenarios" / active_twin() / scenario
                      / "calibration.json").read_text("utf-8"))  # fmt: skip
    _, _, fx = load_net()
    net = sumo_net(str(fx.net))
    ends = np.array([net.getEdge(e).getToNode().getCoord() for e in cal["edges"]])
    (cx, cy), pw, ph = ends.mean(0), 955, 573
    half = (75, 75 * ph / pw)
    views = {"tekel": {"box": [cx - half[0], cy - half[1], cx + half[0], cy + half[1]]}}
    video = cv2.VideoCapture(str(clip))
    secs = min(video.get(cv2.CAP_PROP_FRAME_COUNT) / video.get(cv2.CAP_PROP_FPS), 60.0)
    [r] = record_all([(f"real_{scenario}", dict(scenario=scenario, strategy="b0", seed=seed,
                       begin_s=1800, window_s=int(secs) + 3, views=views))])  # fmt: skip
    scene, v = C.Scene(net, r["boxes"]["tekel"], (pw, ph), OSM), r["views"]["tekel"]
    font = C.fonts()
    page = Page("Gerçek kamera ve simülasyon: aynı sokaklar", "Solda GERÇEK KAYIT (tekel-meydani, yüzler ve "
                f"plakalar bulanık, yalnız yerel) · sağda SİMÜLASYON {r['twin']}, {scenario}, tohum {seed} · 1× hız · "
                "Harita: © OpenStreetMap katkıcıları", [
        (0, "Solda Tekel kamerası, sağda aynı kavşağın dijital ikizi."),
        (15, "İkizdeki trafik miktarı bu kaydın sayımından geliyor; araçlar birebir aynı değil."),
        (32, "Kamera yalnızca simülasyonun talebini ayarlar. Trafik ışıklarını yönetmez."),
    ], secs)  # fmt: skip
    rows = [(net.getEdge(e).getName() or e, q["counted_mean_vph"], q["model_mean_vph"])
            for e, q in cal["edges"].items()]  # fmt: skip
    film = C.Film(REPO_ROOT / "_local" / "evidence" / "5_gercek_ve_simulasyon.mp4")
    for k in range(int(secs * FPS)):
        ok, img = video.read()
        i, f = k // FPS, (k % FPS) / FPS
        if not ok or i + 1 >= len(v["frames"]):
            break
        real = cv2.resize(cv2.cvtColor(img[78:978, 0:1500], cv2.COLOR_BGR2RGB), (pw, ph),
                          interpolation=cv2.INTER_AREA)  # fmt: skip
        sim = scene.frame(v["frames"][i], v["frames"][i + 1], f, v["signals"][i])
        frame = page.compose(k / FPS, "", [(real, "Gerçek kamera", []), (sim, "Simülasyon", [])])
        film.add(_flows(frame, rows, font, TOP + ph))
    video.release()
    return film.close()


def _flows(frame: np.ndarray, rows: list[tuple[str, float, float]], font, y: int) -> np.ndarray:
    """Counted and simulated vehicles per hour under the two pictures."""
    from PIL import Image, ImageDraw

    img = Image.fromarray(frame)
    d = ImageDraw.Draw(img)
    d.text((36, y + 44), "Geçen araç, saatte (kaydın ortalaması)", font=font(27, True), fill=INK, anchor="lm")  # fmt: skip
    for x, text in ((1000, "kamera saydı"), (1400, "simülasyonda")):
        d.text((x, y + 44), text, font=font(25), fill=SOFT, anchor="lm")
    for i, (street, counted, model) in enumerate(rows):
        yy = y + 104 + 56 * i
        d.text((36, yy), street, font=font(28), fill=INK, anchor="lm")
        for x, value in ((1000, counted), (1400, model)):
            d.text((x, yy), f"{value:.0f}", font=font(34, True), fill=INK, anchor="lm")
    return np.asarray(img)


VIDEOS = {"jam": jam, "before_after": before_after, "ambulance": ambulance, "areas": areas}


def main(argv: list[str] | None = None) -> None:
    from corridor_ai.reporting.demo_data import refuse_held_out

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--only", nargs="+", choices=list(VIDEOS), default=list(VIDEOS))
    ap.add_argument("--package", default="s1_acyclic")
    ap.add_argument("--seed", type=int, default=2000)
    ap.add_argument("--camera-clip", type=Path, help="real against simulated (local only)")
    ap.add_argument("--camera-scenario", help="its camera_calibrated_* scenario")
    args = ap.parse_args(argv)
    refuse_held_out(ap, args.seed)
    if args.camera_clip:
        if not args.camera_scenario:
            ap.error("--camera-clip needs --camera-scenario")
        print("written", real_vs_simulated(args.camera_clip, args.camera_scenario, args.seed))
        return
    for v in args.only:
        print("written", VIDEOS[v](args.package, args.seed), flush=True)


if __name__ == "__main__":
    main()
