"""Figures and animations for the presentation (presentation/figures, presentation/video).

    python -m corridor_ai.reporting.presentation_media [--data DIR] [--out presentation/video]

ASSUMPTION: ffmpeg is not installed and sumo-gui needs XQuartz on macOS, so instead of a screen
recording of sumo-gui the animations are drawn from the same files the dashboard replays
(corridor_ai.reporting.demo_data): every vehicle's position once a second. Output is animated
GIF (Pillow): replay_side_by_side.gif (the same traffic under two controllers) and
greenwave_timespace.gif (the ambulance's path with and without the green wave). Generated,
gitignored; `make presentation` rebuilds them.
"""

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
STATIONS = {
    "649742760#0": "Cumhuriyet Blv. → Fevzipaşa",
    "1557925054#2": "Cumhuriyet Blv. → Alsancak",
}


def figures(out: Path = FIG_OUT) -> dict[str, str]:
    """All presentation figures with their captions; writes out/FIGURES.md."""
    import shutil

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    out.mkdir(parents=True, exist_ok=True)
    captions: dict[str, str] = {}

    def save(fig, stem: str, caption: str) -> None:
        fig.tight_layout()
        fig.savefig(out / f"{stem}.png", dpi=160)
        fig.savefig(out / f"{stem}.svg")
        plt.close(fig)
        captions[stem] = caption

    res = RESULTS / "results.json"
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
    ap.add_argument("--figures-only", action="store_true")
    args = ap.parse_args(argv)
    print(f"figures: {', '.join(figures())}")
    if args.figures_only:
        return
    for make in (replay_gif, greenwave_gif):
        p = make(args.data, args.out)
        print(f"written {p} ({p.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
