"""Figures and animations for the presentation (presentation/figures, presentation/video).

    python -m corridor_ai.reporting.presentation_media [--data DIR] [--out presentation/video]

ASSUMPTION: ffmpeg is not installed and sumo-gui needs XQuartz on macOS, so instead of a screen
recording of sumo-gui the animations are drawn from the same files the dashboard replays
(corridor_ai.reporting.demo_data): every vehicle's position once a second. Output is animated
GIF (Pillow): replay_side_by_side.gif (the same traffic under two controllers) and
greenwave_timespace.gif (the ambulance's path with and without the green wave). Generated,
gitignored; `make presentation` rebuilds them.
"""

# ruff: noqa: E501  (diagram labels and captions)

from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

from corridor_ai.common.paths import REPO_ROOT

DATA = REPO_ROOT / "dashboard" / "public" / "data"
OUT = REPO_ROOT / "presentation" / "video"
NAMES = {"fixed_time": "Fixed-time (today)", "webster": "Webster", "dqn": "DQN (AI)",
         "ippo": "IPPO (AI)"}  # fmt: skip


def replay_gif(data: Path, out: Path, seconds: int = 150, fps: int = 10) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation, PillowWriter

    r = json.load(gzip.open(data / "replay.json.gz", "rt"))
    ctrls = r["meta"]["controllers"]
    w, h = r["meta"]["size_m"]
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 5.0), dpi=80)
    dots = []
    for ax in axes:
        for road in r["roads"]:
            ax.plot(road[0::2], road[1::2], color="#c3cad3", lw=0.8, zorder=1)
        ax.set_xlim(0, w)
        ax.set_ylim(0, h)
        ax.set_aspect("equal")
        ax.axis("off")
        dots.append(ax.scatter([], [], s=6, zorder=2))
    texts = [ax.set_title("", fontsize=10) for ax in axes]
    fig.text(0.5, 0.02, f"SIMULATION · SUMO digital twin, {r['meta']['fixture']}, seed "
             f"{r['meta']['seed']} · blue moving, red stopped · same traffic both sides",
             ha="center", fontsize=8, color="#555")  # fmt: skip
    n = min(seconds, r["meta"]["window_s"])

    def frame(t):
        for k, c in enumerate(ctrls):
            f = r["runs"][c]["frames"][t]
            xy = [(f[i + 1], f[i + 2]) for i in range(0, len(f), 4)]
            stopped = [f[i + 3] for i in range(0, len(f), 4)]
            dots[k].set_offsets(xy or [(0, 0)])
            dots[k].set_color(["#d1242f" if s else "#2f6fdb" for s in stopped] or ["none"])
            texts[k].set_text(f"{NAMES.get(c, c)}: {r['runs'][c]['halted'][t]} stopped, "
                              f"{r['runs'][c]['mean_speed_kmh'][t]:.0f} km/h")  # fmt: skip
        return dots

    out.mkdir(parents=True, exist_ok=True)
    path = out / "replay_side_by_side.gif"
    FuncAnimation(fig, frame, frames=n).save(path, writer=PillowWriter(fps=fps))
    plt.close(fig)
    return path


def greenwave_gif(data: Path, out: Path, fps: int = 12) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.animation import FuncAnimation, PillowWriter

    gw = json.loads((data / "greenwave.json").read_text())
    runs = gw["runs"]
    t_max = max(runs[k]["trajectory"][-1][0] for k in runs)
    L = gw["meta"]["route_length_m"] / 1000
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=80)
    colour = {"G": "#3fb950", "g": "#3fb950", "y": "#d29922", "Y": "#d29922"}
    for li in gw["lights"]:
        s = runs["with"]["states"].get(li["tls"], "")
        for t, ch in enumerate(s[: int(t_max)]):
            ax.plot([t, t + 1], [li["pos_m"] / 1000] * 2, color=colour.get(ch, "#d1242f"), lw=3,
                    solid_capstyle="butt", alpha=0.7)  # fmt: skip
    (with_line,) = ax.plot([], [], color="#2f6fdb", lw=3, label="with green wave")
    (without_line,) = ax.plot([], [], color="#555", lw=2, ls="--", label="without")
    ax.set_xlim(0, t_max)
    ax.set_ylim(0, L)
    ax.set_xlabel("time since dispatch (s)")
    ax.set_ylabel("distance along the corridor (km)")
    ax.legend(loc="upper left", fontsize=9, frameon=False)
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

    out.mkdir(parents=True, exist_ok=True)
    path = out / "greenwave_timespace.gif"
    FuncAnimation(fig, frame, frames=int(t_max // step) + 8).save(
        path, writer=PillowWriter(fps=fps)
    )
    plt.close(fig)
    return path


# ---- figures (PNG + SVG, each with caption and source) --------------------------------------
FIG_OUT = REPO_ROOT / "presentation" / "figures"
RESULTS = REPO_ROOT / "ai" / "reports" / "results_v1.0"
TWIN = REPO_ROOT / "simulation" / "validation" / "results.json"
DETECTION = REPO_ROOT / "edge" / "reports" / "detection"
NET = REPO_ROOT / "simulation" / "network" / "izmir_twin_v1" / "twin.net.xml.gz"
CAMERA_SCENARIOS = REPO_ROOT / "simulation" / "scenarios" / "izmir_twin_v1"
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
        "sumo": (0.3, 3.6, 2.6, 1.3, "SUMO digital twin\nizmir_twin_v1\n(OSM network, IZUM demand)", sim),
        "bridge": (4.2, 3.6, 2.8, 1.3, "ai-bridge\nfixed-time · Webster · DQN · IPPO\nphase machine, green wave", ai),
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
        "edge": (2.6, 2.2, 2.2, 1.6, "Edge: YOLOv8n +\ntracking, count line\nper lane", c),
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
        f = flows.get(eid, {}).get("measured_mean_vph")
        label = (
            f"{name}\n{f:.0f} veh/h measured"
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
         f"Alsancak Station. Measured flows: {src} (mean of its 5-min bins). Source: SUMO network "
         "simulation/network/izmir_twin_v1 (OpenStreetMap).")  # fmt: skip


def timespace(data: Path, save) -> None:
    import matplotlib.pyplot as plt

    d = json.loads((data / "greenwave.json").read_text())
    colours = {"G": "#2da44e", "g": "#2da44e", "y": "#d29922", "r": "#d1242f"}
    fig, ax = plt.subplots(figsize=(9, 4.6))
    w, wo = d["runs"]["with"], d["runs"]["without"]
    t_end = max(w["trajectory"][-1][0], wo["trajectory"][-1][0])
    for light in d["lights"]:
        s = w["states"][light["tls"]]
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
    ax.legend(fontsize=8, frameon=False, loc="upper left")
    ax.spines[["top", "right"]].set_visible(False)
    m = d["meta"]
    save(fig, "greenwave_timespace",
         f"Green-wave time–space diagram: one ambulance on the {m['route']} route "
         f"({m['route_length_m'] / 1000:.1f} km), base controller {m['controller']}, seed "
         f"{m['seed']}; bands show the signal the ambulance faces at each light in the run with "
         "the green wave. One run only; the 10-seed results are in ev_transit_with_without. "
         f"Source: {m['source']}.")  # fmt: skip


def scorecard_figure(save) -> None:
    import matplotlib.pyplot as plt

    res = json.loads((RESULTS / "results.json").read_text())
    rows = res["scorecard"]
    import textwrap

    def cell(text: str, width: int) -> str:
        return textwrap.fill(text, width)

    cells = [[cell(r["kpi"], 26), cell(r.get("target", ""), 24),
              cell(r.get("result") or "–", 52),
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
         f"ai/reports/results_v1.0/REPORT.md). Held-out seeds {seeds[0]}–{seeds[-1]}; each row "
         "names its scenario in REPORT.md. Source: ai/reports/results_v1.0/results.json (SUMO "
         "digital twin izmir_twin_v1, simulation).")  # fmt: skip


STATIONS = {
    "649742760#0": "Cumhuriyet Blv. → Fevzipaşa",
    "1557925054#2": "Cumhuriyet Blv. → Alsancak",
}


def figures(out: Path = FIG_OUT, data: Path = DATA) -> dict[str, str]:
    """All presentation figures with their captions; writes out/FIGURES.md."""
    import shutil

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
        for stem, cap in json.loads(res.read_text())["figures"].items():
            for ext in ("png", "svg"):
                shutil.copy(RESULTS / "figures" / f"{stem}.{ext}", out / f"{stem}.{ext}")
            captions[stem] = cap
    if TWIN.exists():
        d = json.loads(TWIN.read_text())
        scen = [s for s in ("base", "am_peak", "pm_peak") if s in d["scenarios"]]
        fig, axes = plt.subplots(1, len(STATIONS), figsize=(9, 3.4), sharey=False)
        for ax, (edge, label) in zip(axes, STATIONS.items(), strict=True):
            model, count = [], []
            for s in scen:
                rows = [g for r in d["scenarios"][s]["runs"] for g in r["geh"] if g["edge"] == edge]
                model.append(sum(g["model_vph"] for g in rows) / max(len(rows), 1))
                count.append(rows[0]["count_vph"] if rows else float("nan"))
            x = range(len(scen))
            ax.bar([i - 0.2 for i in x], count, 0.4, label="IZUM count", color="#8a94a6")
            ax.bar([i + 0.2 for i in x], model, 0.4, label="twin (mean of seeds)", color="#2f6fdb")
            ax.set_xticks(list(x), scen)
            ax.set_title(label, fontsize=10)
            ax.set_ylabel("vehicles / h")
            ax.spines[["top", "right"]].set_visible(False)
        axes[0].legend(fontsize=8, frameon=False)
        seeds = d["seeds"]
        save(fig, "twin_validation_flows",
             "Digital twin validation: hourly flow at the two IZUM count stations, counted vs "
             f"simulated (seeds {seeds[0]}–{seeds[-1]}). The twin carries about a quarter to "
             "half of the counted flow without gridlock, so GEH < 5 is not reached (0 % of "
             "bins). Source: simulation/validation/results.json (IZUM counts, SUMO "
             "izmir_twin_v1).")  # fmt: skip
    ev = DETECTION / "eval_public.json"
    if ev.exists():
        d = json.loads(ev.read_text())["models"]
        classes = ["car", "bus", "light_commercial", "motorcycle", "ambulance"]
        before = [(d["before"]["per_class"].get(c) or {}).get("ap50") or 0 for c in classes]
        after = [d["after"]["per_class"][c]["ap50"] for c in classes]
        fig, ax = plt.subplots(figsize=(7.5, 3.4))
        x = range(len(classes))
        ax.bar(
            [i - 0.2 for i in x], before, 0.4, label="before: COCO YOLOv8n, mapped", color="#8a94a6"
        )
        ax.bar(
            [i + 0.2 for i in x], after, 0.4, label="after: fine-tuned izmir_v1", color="#2f6fdb"
        )
        ax.set_xticks(list(x), classes)
        ax.set_ylabel("AP50")
        ax.set_ylim(0, 1)
        ax.legend(fontsize=8, frameon=False)
        ax.spines[["top", "right"]].set_visible(False)
        n = d["after"]["images"]
        save(fig, "detection_ap50",
             f"Vehicle detection before and after fine-tuning, AP50 per class on {n} held-out "
             "real images (Open Images test split; no Izmir images). Cars got worse (0.59 → "
             "0.50); ambulances went from not detectable to 0.85; fire trucks have no training "
             "data. Source: edge/reports/detection/eval_public.json.")  # fmt: skip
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
    for make in (replay_gif, greenwave_gif):
        p = make(args.data, args.out)
        print(f"written {p} ({p.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
