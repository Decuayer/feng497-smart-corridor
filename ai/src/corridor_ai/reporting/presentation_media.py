"""Figures and videos for the presentation (presentation/figures, presentation/video).

    python -m corridor_ai.reporting.presentation_media [--data DIR] [--out presentation/video]

The videos are drawn from the recordings that the dashboard replays (reporting.replay_v2 and
demo_data): every vehicle's position once a second, nothing invented or smoothed. With ffmpeg they
are MP4, without it animated GIF. Generated and gitignored; `make presentation` rebuilds them.
"""

# ruff: noqa: E501  (diagram labels and captions)

from __future__ import annotations

import argparse
import gzip
import json
import shutil
from pathlib import Path

import numpy as np

from corridor_ai.common.paths import REPO_ROOT

DATA = REPO_ROOT / "dashboard" / "public" / "data"
OUT = REPO_ROOT / "presentation" / "video"
FAST, SLOW, STOPPED = "#257de0", "#f2a600", "#ec4647"
STOPPED_KMH, SLOW_KMH = 5, 20  # as in the dashboard (src/lib/replay.ts)


def save_video(anim, out: Path, stem: str, fps: int) -> Path:
    from matplotlib.animation import FFMpegWriter, PillowWriter

    out.mkdir(parents=True, exist_ok=True)
    if shutil.which("ffmpeg"):
        path = out / f"{stem}.mp4"
        extra = ["-pix_fmt", "yuv420p", "-crf", "20"]  # plays in PowerPoint and browsers
        anim.save(path, writer=FFMpegWriter(fps=fps, codec="libx264", extra_args=extra))
    else:
        path = out / f"{stem}.gif"
        anim.save(path, writer=PillowWriter(fps=min(fps, 12)))
    return path


def decode(blob: bytes) -> list[tuple[np.ndarray, np.ndarray]]:
    """Inverse of replay_v2.encode: per second the positions (n x 2, metres) and speeds (km/h)."""
    raw, i, out = gzip.decompress(blob), 0, []
    while i < len(raw):
        n = int(np.frombuffer(raw, "<u2", 1, i)[0])
        xy = np.frombuffer(raw, "<u2", 2 * n, i + 2 + 2 * n).reshape(2, n).T / 10
        out.append((xy, np.frombuffer(raw, "u1", n, i + 2 + 6 * n)))
        i += 2 + 7 * n
    return out


def replay_video(data: Path, out: Path, scenario: str = "pm_peak_100", fps: int = 30) -> Path:
    """The same traffic under two strategies, side by side. A frame is one recorded
    second, or every second one in recordings of more than 30 min: the video lasts about a minute.
    """
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation

    folder = data / "replay" / scenario
    meta = json.loads(gzip.decompress((folder / "meta.json.gz").read_bytes()))
    names = list(meta["runs"])[:2]
    step = max(1, round(meta["window_s"] / 1800))
    chunks = range(meta["window_s"] // meta["chunk_s"])
    frames = {n: [f for k in chunks for f in decode((folder / n / f"{k}.bin.gz").read_bytes())]
              for n in names}  # fmt: skip
    w, h = meta["size_m"]
    fig, axes = plt.subplots(1, 2, figsize=(16, 9), dpi=120)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.88, bottom=0.07, wspace=0.02)
    dots, numbers = [], []
    for ax, n in zip(axes, names, strict=True):
        for lanes, *pts in meta["roads"]:
            ax.plot(pts[0::2], pts[1::2], color="#d5d9df", lw=0.7 * lanes, zorder=1)
        ax.set(xlim=(0, w), ylim=(0, h), aspect="equal")
        ax.axis("off")
        dots.append(ax.scatter([], [], s=7, zorder=2, linewidths=0))
        ax.set_title(f"{strategy_name(n)}\n", fontsize=16, loc="left", color="#191919")
        numbers.append(ax.text(0, 1.012, "", transform=ax.transAxes, fontsize=12, color="#444"))
    clock = fig.text(0.5, 0.945, "", ha="center", fontsize=14, color="#191919")
    fig.text(0.5, 0.025, f"SIMULATION, not a field result · SUMO digital twin izmir_twin_v2, {scenario}, seed {meta['seed']} · "
             f"one run per side, same traffic, {fps * step}× speed · blue moving, yellow under 20 km/h, red standing", ha="center", fontsize=11, color="#555")  # fmt: skip
    palette = np.array([matplotlib.colors.to_rgba(c) for c in (STOPPED, SLOW, FAST)])

    def frame(t: int):
        for k, n in enumerate(names):
            xy, kmh = frames[n][t]
            dots[k].set_offsets(xy if len(xy) else np.empty((0, 2)))
            dots[k].set_color(palette[np.digitize(kmh, (STOPPED_KMH, SLOW_KMH))])
            q = min(t // meta["sample_s"], len(meta["runs"][n]["series"]["vehicles"]) - 1)
            v = {key: x[q] for key, x in meta["runs"][n]["series"].items()}
            numbers[k].set_text(f"{v['vehicles']:,.0f} vehicles · {v['mean_speed_kmh']:.0f} km/h · "
                                f"delay so far {v['total_delay_veh_h']:,.0f} veh-h")  # fmt: skip
        clock.set_text(f"{t // 60:02d}:{t % 60:02d} min after the switch")
        return dots

    path = save_video(
        FuncAnimation(fig, frame, frames=range(0, meta["window_s"], step)),
        out,
        "replay_side_by_side",
        fps,
    )
    plt.close(fig)
    return path


def strategy_name(strategy: str) -> str:
    from corridor_ai.reporting.results_v2_0_report import name

    return name(strategy)


def greenwave_video(data: Path, out: Path, fps: int = 12) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation

    gw = json.loads((data / "greenwave.json").read_text())
    runs = gw["runs"]
    t_max = max(runs[k]["trajectory"][-1][0] for k in runs)
    L = gw["meta"]["route_length_m"] / 1000
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=160)
    colour = {"G": "#3fb950", "g": "#3fb950", "y": "#d29922", "Y": "#d29922"}
    for li in gw["lights"]:
        s = runs["with"]["states"].get(li["edge"], "")
        for t, ch in enumerate(s[: int(t_max)]):
            ax.plot([t, t + 1], [li["pos_m"] / 1000] * 2, color=colour.get(ch, "#d1242f"), lw=3,
                    solid_capstyle="butt", alpha=0.7)  # fmt: skip
    (with_line,) = ax.plot([], [], color="#2f6fdb", lw=3, label="with green wave")
    (without_line,) = ax.plot([], [], color="#555", lw=2, ls="--", label="without")
    ax.set_xlim(0, t_max)
    ax.set_ylim(0, L)
    ax.set_xlabel("time since dispatch (s)")
    ax.set_ylabel("distance along the corridor (km)")
    ax.legend(loc="lower right", fontsize=9, frameon=True, framealpha=0.95, edgecolor="none")
    ax.spines[["top", "right"]].set_visible(False)
    title = ax.set_title("", fontsize=10)
    fig.subplots_adjust(bottom=0.17)
    fig.text(0.5, 0.01, "SIMULATION · one ambulance, same seed and traffic · bands: the signal "
             "it faces (green wave run)", ha="center", fontsize=8, color="#555")  # fmt: skip
    step = 4

    def frame(i):
        t = i * step
        for line, k in ((with_line, "with"), (without_line, "without")):
            pts = [p for p in runs[k]["trajectory"] if p[0] <= t]
            line.set_data([p[0] for p in pts], [p[1] / 1000 for p in pts])
        title.set_text(f"t = {t} s · transit: with {runs['with']['transit_s']} s, without "
                       f"{runs['without']['transit_s']} s")  # fmt: skip
        return with_line, without_line

    anim = FuncAnimation(fig, frame, frames=int(t_max // step) + 8)
    path = save_video(anim, out, "greenwave_timespace", fps)
    plt.close(fig)
    return path


# ---- figures (PNG + SVG, each with caption and source) --------------------------------------
FIG_OUT = REPO_ROOT / "presentation" / "figures"
RESULTS = REPO_ROOT / "ai" / "reports" / "results_v2.0"
TWIN_FIGURES = REPO_ROOT / "simulation" / "validation" / "figures"
DETECTION = REPO_ROOT / "edge" / "reports" / "detection"
NET = REPO_ROOT / "simulation" / "network" / "izmir_twin_v2" / "twin.net.xml.gz"
CAMERA_SCENARIOS = REPO_ROOT / "simulation" / "scenarios" / "izmir_twin_v2"
CAMERA_EDGES = {"1304275014": "Talatpaşa Blv. inbound", "634192220": "Ziya Gökalp Blv. link"}
STATUS_COLOURS = {"met": "#3fb950", "partial": "#d29922", "not_met": "#d1242f",
                  "pending": "#8a94a6"}  # fmt: skip


def _boxes(ax, boxes, arrows, title: str) -> None:
    """A box-and-arrow diagram: boxes = {key: (x, y, w, h, text, colour)}, arrows = [(a, b, label)]."""
    from matplotlib.patches import FancyBboxPatch

    for x, y, w, h, text, colour in boxes.values():
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    fc=colour, ec="#30363d", lw=1))  # fmt: skip
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8, wrap=True)
    for a, b, label in arrows:
        xa, ya, wa, ha, *_ = boxes[a]
        xb, yb, wb, hb, *_ = boxes[b]
        p0, p1 = (xa + wa / 2, ya + ha / 2), (xb + wb / 2, yb + hb / 2)
        # leave each box at its edge facing the other box
        if abs(p1[0] - p0[0]) > abs(p1[1] - p0[1]):
            s = 1 if p1[0] > p0[0] else -1
            p0, p1 = (p0[0] + s * wa / 2, p0[1]), (p1[0] - s * wb / 2, p1[1])
        else:
            s = 1 if p1[1] > p0[1] else -1
            p0, p1 = (p0[0], p0[1] + s * ha / 2), (p1[0], p1[1] - s * hb / 2)
        ax.annotate("", p1, p0, arrowprops={"arrowstyle": "-|>", "color": "#444", "lw": 1.2})
        if label:
            ax.text((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 + 0.12, label, ha="center",
                    fontsize=7, color="#444")  # fmt: skip
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6)
    ax.axis("off")
    ax.set_title(title, fontsize=11)


def architecture(save) -> None:
    import matplotlib.pyplot as plt

    sim, ai, be, hw, ui, cam = "#dbe8fb", "#d9f2de", "#fbefd5", "#eceff3", "#f3e1f7", "#fde2e1"
    fig, ax = plt.subplots(figsize=(10, 5))
    boxes = {
        "sumo": (0.3, 3.6, 2.6, 1.3, "SUMO digital twin\nizmir_twin_v2\n(OSM network, IZUM demand)", sim),
        "bridge": (4.2, 3.6, 2.8, 1.3, "ai-bridge\nfixed-time · Webster\nmax-pressure · MARL\nphase machine, green wave", ai),
        "mqtt": (4.2, 1.2, 2.8, 1.2, "MQTT broker (Mosquitto)\nACL per service", be),
        "backend": (8.3, 3.6, 3.2, 1.3, "Backend (FastAPI)\nvalidation, gateway, REST, WebSocket", be),
        "ui": (8.3, 1.2, 3.2, 1.2, "Operator dashboard\n(Next.js)", ui),
        "hw": (0.3, 1.2, 2.6, 1.2, "Simulated ESP32 controllers\n+ V2I transponders", hw),
        "cam": (0.3, 0.05, 2.6, 0.8, "Tekel camera (edge, counts only)", cam),
    }  # fmt: skip
    arrows = [("sumo", "bridge", "TraCI"), ("bridge", "mqtt", "signal commands"),
              ("mqtt", "hw", "control/<id>"), ("mqtt", "backend", ""), ("backend", "ui", "REST + WS"),
              ("cam", "mqtt", "observability")]  # fmt: skip
    _boxes(ax, boxes, arrows, "System architecture (simulation and testbench only)")
    ax.text(6, -0.25, "Camera counts never reach control/… or a controller (ADR 0006); they may "
            "only set the twin's simulated demand (ADR 0008).", ha="center", fontsize=7.5)  # fmt: skip
    save(fig, "system_architecture",
         "System architecture of the demo stack: every signal decision is made by the ai-bridge on "
         "the SUMO digital twin and checked by the phase machine and the backend gateway; the "
         "ESP32 controllers and V2I transponders are simulators. Drawn from the repository's "
         "docker-compose.yml and ADRs 0006/0008/0009.")  # fmt: skip


def pipeline(save) -> None:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(10, 3.2))
    c = "#dbe8fb"
    boxes = {
        "cam": (0.1, 2.2, 2.0, 1.6, "Public IZUM stream\nTekel Meydanı\n(1 connection, budget)", "#fde2e1"),
        "edge": (2.6, 2.2, 2.2, 1.6, "Edge: YOLOv8 +\ntracking, count line\nper lane", c),
        "bins": (5.3, 2.2, 2.0, 1.6, "5-min counts\nby class\n(numbers only)", c),
        "twin": (7.8, 2.2, 2.0, 1.6, "Twin demand on\nTalatpaşa / Ziya\nGökalp entries", "#d9f2de"),
        "geh": (10.1, 2.2, 1.8, 1.6, "GEH per\n5-min bin\nvs target", "#fbefd5"),
        "off": (5.3, 0.2, 4.5, 1.1, "Camera offline or no recent bin → IZUM profile (logged)", "#eceff3"),
    }  # fmt: skip
    arrows = [("cam", "edge", ""), ("edge", "bins", ""), ("bins", "twin", ""), ("twin", "geh", ""),
              ("bins", "off", "")]  # fmt: skip
    _boxes(ax, boxes, arrows, "Camera → digital twin (ADR 0008): counts set demand, never signals")
    ax.set_ylim(0, 4.3)
    save(fig, "camera_twin_pipeline",
         "Camera → twin pipeline: recorded or live 5-min counts of the Tekel camera set how many "
         "vehicles enter the twin on the two edges the camera sees; every other entry keeps the "
         "IZUM profile. No frame or image leaves the edge. Source: ADR 0008, "
         "simulation/tools/corridor_twin/camera.py, ai/src/corridor_ai/bridge/live_demand.py.")  # fmt: skip


def lane_map(save) -> None:
    import matplotlib.pyplot as plt
    import sumolib

    net = sumolib.net.readNet(str(NET))
    centre = net.getEdge("1304275014").getShape()[-1]
    radius = 450.0
    fig, ax = plt.subplots(figsize=(6.5, 6.5))
    for e in net.getEdges():
        shp = e.getShape()
        if min((x - centre[0]) ** 2 + (y - centre[1]) ** 2 for x, y in shp) > radius**2:
            continue
        xs, ys = zip(*shp, strict=True)
        hit = e.getID() in CAMERA_EDGES
        ax.plot(
            xs,
            ys,
            color="#d1242f" if hit else "#b8c0cc",
            lw=4 if hit else 1,
            zorder=3 if hit else 1,
        )
    for tls in net.getTrafficLights():
        x, y = tls.getConnections()[0][0].getEdge().getToNode().getCoord()
        if (x - centre[0]) ** 2 + (y - centre[1]) ** 2 < radius**2:
            ax.plot(x, y, "o", ms=4, color="#2f6fdb", zorder=4)
    sessions = sorted(CAMERA_SCENARIOS.glob("camera_calibrated_*/calibration.json"))
    flows = json.loads(sessions[-1].read_text())["edges"] if sessions else {}
    for i, (eid, name) in enumerate(CAMERA_EDGES.items()):
        x, y = net.getEdge(eid).getShape()[0]
        f = flows.get(eid, {}).get("counted_mean_vph")
        label = (
            f"{name}\n{f:.0f} veh/h counted"
            if f is not None
            else f"{name}\n(no recorded session yet)"
        )
        ax.annotate(label, (x, y), (x + (60 if i else -320), y + 120 + 80 * i), fontsize=8,
                    arrowprops={"arrowstyle": "-", "color": "#d1242f"})  # fmt: skip
    ax.set_xlim(centre[0] - radius, centre[0] + radius)
    ax.set_ylim(centre[1] - radius, centre[1] + radius)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Tekel camera lanes in the digital twin (Alsancak)", fontsize=11)
    src = (f"latest session {sessions[-1].parent.name}" if sessions
           else "no camera-calibrated session built yet")  # fmt: skip
    save(fig, "tekel_lanes_map",
         "The two twin edges the tekel-meydani camera counts (red; contract lane map "
         "shared/contracts/registry/lane_map.json), signalised junctions in blue, 450 m around "
         f"Alsancak Station. Automatic counts: {src} (mean of its 5-min bins); the automatic count "
         "finds about 71 % of the vehicles (edge/reports/flows). Source: SUMO network "
         "simulation/network/izmir_twin_v2 (OpenStreetMap).")  # fmt: skip


def timespace(data: Path, save) -> None:
    import matplotlib.pyplot as plt

    d = json.loads((data / "greenwave.json").read_text())
    colours = {"G": "#2da44e", "g": "#2da44e", "y": "#d29922", "r": "#d1242f"}
    fig, ax = plt.subplots(figsize=(9, 4.6))
    w, wo = d["runs"]["with"], d["runs"]["without"]
    t_end = max(w["trajectory"][-1][0], wo["trajectory"][-1][0])
    for light in d["lights"]:
        s = w["states"][light["edge"]]
        km = light["pos_m"] / 1000
        start = 0
        for t1 in range(1, min(len(s), t_end) + 1):  # one segment per run of equal states
            if t1 == min(len(s), t_end) or s[t1] != s[start]:
                ax.plot([start, t1], [km, km], color=colours.get(s[start], "#d1242f"), lw=3,
                        solid_capstyle="butt")  # fmt: skip
                start = t1
    for run, style, label in ((w, "-", f"with green wave ({w['transit_s']} s)"),
                              (wo, "--", f"without ({wo['transit_s']} s)")):  # fmt: skip
        t, x = zip(*run["trajectory"], strict=True)
        ax.plot(t, [v / 1000 for v in x], style, color="#2f6fdb" if style == "-" else "#57606a",
                lw=2, label=label)  # fmt: skip
    ax.set_xlabel("time since the EV entered the route (s)")
    ax.set_ylabel("distance along the route (km)")
    ax.legend(fontsize=8, frameon=True, framealpha=0.95, edgecolor="none", loc="lower right")
    ax.spines[["top", "right"]].set_visible(False)
    m = d["meta"]
    save(fig, "greenwave_timespace",
         f"Green-wave time–space diagram: one ambulance on the {m['route']} route "
         f"({m['route_length_m'] / 1000:.1f} km), base controller {m['controller']}, seed "
         f"{m['seed']}; bands show the signal the ambulance faces at each light in the run with "
         "the green wave. One run only; the results over all seeds are in green_wave. "
         f"Source: {m['source']}.")  # fmt: skip


def scorecard_value(r: dict) -> str:
    if "measured_pct" in r:
        text = f"{r['measured_pct']:+.1f} % ± {r['ci95_pct']:.1f} (signals alone)"
        for w in r.get("with_measures", []):
            if w["package"].endswith("|street_package"):  # each measure alone is in REPORT.md
                text += f"; {w['measured_pct']:+.1f} % ± {w['ci95_pct']:.1f} with both street works"
        return text.replace("-", "−")
    if "measured_text" in r:
        return r["measured_text"]
    return f"{r['measured']:g}" if "measured" in r else "–"


def scorecard_figure(save) -> None:
    import matplotlib.pyplot as plt

    res = json.loads((RESULTS / "results.json").read_text())
    rows = res["scorecard"]
    import textwrap

    def cell(text: str, width: int) -> str:
        return textwrap.fill(text, width)

    cells = [[cell(r["kpi"], 26), cell(r.get("target", ""), 24),
              cell(scorecard_value(r), 52),
              cell(r["status"].replace("_", " ") + (f": {r['owner']}" if r.get("owner") else ""), 16)]
             for r in rows]  # fmt: skip
    lines = [max(c.count("\n") + 1 for c in row) for row in cells]
    fig, ax = plt.subplots(figsize=(12, 0.3 * sum(lines) + 0.3 * len(rows) + 0.6))
    ax.axis("off")
    tab = ax.table(cells, colLabels=["Proposal KPI", "Target", "Measured (simulation)", "Status"],
                   loc="upper center", cellLoc="left", colWidths=[0.2, 0.19, 0.45, 0.16])  # fmt: skip
    tab.auto_set_font_size(False)
    tab.set_fontsize(8)
    unit = 1.0 / (sum(lines) + len(rows) + 1.5)
    for (i, _), c in tab.get_celld().items():
        c.set_height(unit * (1.5 if i == 0 else lines[i - 1] + 1))
        c.PAD = 0.03
    for i, r in enumerate(rows, start=1):
        tab[i, 3].set_facecolor(STATUS_COLOURS.get(r["status"], "#ffffff") + "55")
    for j in range(4):
        tab[0, j].set_facecolor("#eceff3")
        tab[0, j].set_text_props(weight="bold")
    seeds = res["meta"]["seeds"]
    save(fig, "kpi_scorecard",
         "KPI scorecard against the proposal targets (met / partial / not met / pending, rule in "
         f"ai/reports/results_v2.0/REPORT.md). Held-out seeds {seeds[0]}–{seeds[-1]}; each row "
         "names its scenario in REPORT.md. Source: ai/reports/results_v2.0/results.json (SUMO "
         "digital twin izmir_twin_v2, simulation).")  # fmt: skip


def figures(out: Path = FIG_OUT, data: Path = DATA) -> dict[str, str]:
    """All presentation figures with their captions; writes out/FIGURES.md."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    captions: dict[str, str] = {}

    plt.rcParams["svg.hashsalt"] = "corridor"  # stable element ids: no diff on rebuild

    def save(fig, stem: str, caption: str) -> None:
        fig.tight_layout()
        fig.savefig(out / f"{stem}.png", dpi=160, metadata={"Software": None})
        fig.savefig(out / f"{stem}.svg", metadata={"Date": None})
        plt.close(fig)
        captions[stem] = caption

    architecture(save)
    pipeline(save)
    if NET.exists():
        lane_map(save)
    if (data / "greenwave.json").exists():
        timespace(data, save)
    res = RESULTS / "results.json"
    if res.exists():
        scorecard_figure(save)
    if res.exists():  # the evaluation's own figures, as the report builder drew them
        for stem, cap in json.loads((RESULTS / "figures" / "captions.json").read_text()).items():
            for ext in ("png", "svg"):
                shutil.copy(RESULTS / "figures" / f"{stem}.{ext}", out / f"{stem}.{ext}")
            captions[stem] = cap
    for stem, cap in {
        "v2_mfd": "Why congestion feeds itself: above about 2,150 vehicles the network serves fewer "
                  "trips. Source: validation runs of izmir_twin_v2, seeds 3000–3004 (simulation).",
        "v2_geh_scatter": "Digital twin against the counts. In both peaks the GEH target is not met; "
                          "off-peak it is. Source: simulation/validation/REPORT_v2.md.",
    }.items():  # fmt: skip
        shutil.copy(TWIN_FIGURES / f"{stem}.png", out / f"{stem}.png")
        captions[stem] = cap
    ev = DETECTION / "eval_one_label.json"
    if ev.exists():
        d = json.loads(ev.read_text())["models"]
        classes = ["car", "bus", "light_commercial", "motorcycle", "ambulance"]
        models = [("before", "stock YOLOv8n", "#8a94a6"), ("after", "fine-tuned alone", "#f47230"),
                  ("per_class", "one model per class (used)", "#257de0")]  # fmt: skip
        fig, ax = plt.subplots(figsize=(8.5, 3.6))
        for k, (key, label, colour) in enumerate(models):
            ap = [(d[key]["per_class"].get(c) or {}).get("ap50") or 0 for c in classes]
            bars = ax.bar(
                [i + (k - 1) * 0.27 for i in range(len(classes))],
                ap,
                0.25,
                label=label,
                color=colour,
            )
            ax.bar_label(bars, fmt="%.2f", fontsize=7, padding=1)
        ax.set_xticks(range(len(classes)), [c.replace("_", " ") for c in classes])
        ax.set_ylabel("AP50")
        ax.set_ylim(0, 1)
        ax.legend(fontsize=8, frameon=False, ncols=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
        ax.spines[["top", "right"]].set_visible(False)
        save(fig, "detection_ap50",
             f"Vehicle detection, AP50 per class on {d['per_class']['images']} held-out public images (Open Images; none "
             "from Izmir), one label per ambulance. Fine-tuning made cars worse, so cars always come from the stock "
             "model. Source: edge/reports/detection/eval_one_label.json.")  # fmt: skip
    bench = DETECTION / "benchmark.json"
    if bench.exists():
        b = json.loads(bench.read_text())
        names = [k for k, v in b["runtimes"].items() if "total_ms" in v]  # Jetson: pending
        p95 = [b["runtimes"][k]["total_ms"]["p95"] for k in names]
        fig, ax = plt.subplots(figsize=(7, 3))
        ax.barh(names, p95, color="#2f6fdb")
        ax.axvline(85, color="k", ls="--", lw=1)
        ax.text(84, len(names) - 0.6, "target 85 ms", ha="right", fontsize=8)
        ax.set_xlabel("frame time, p95 (ms)")
        ax.spines[["top", "right"]].set_visible(False)
        save(fig, "edge_latency",
             f"Edge latency per frame (p95, {b['runtimes'][names[0]]['frames']} frames) on the "
             "development laptop (Apple M-series, macOS arm64); the Jetson/TensorRT target was "
             "not reachable. Source: edge/reports/detection/benchmark.json.")  # fmt: skip
    lines = ["# Figures", "", "Every figure exists as PNG (slides) and SVG (print). Generated by "
             "`make presentation`; do not edit by hand.", ""]  # fmt: skip
    for stem, cap in captions.items():
        lines += [f"## {stem}", "", f"![{stem}]({stem}.png)", "", cap, ""]
    (out / "FIGURES.md").write_text("\n".join(lines), "utf-8")
    return captions


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--data", type=Path, default=DATA)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--figures", type=Path, default=FIG_OUT)
    ap.add_argument("--figures-only", action="store_true")
    args = ap.parse_args(argv)
    print(f"figures: {', '.join(figures(args.figures, args.data))}")
    if args.figures_only:
        return
    for make in (replay_video, greenwave_video):
        p = make(args.data, args.out)
        print(f"written {p} ({p.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
