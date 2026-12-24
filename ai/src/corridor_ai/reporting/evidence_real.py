"""Figures and tables from data that is NOT simulated: municipal open data and camera counts.

    python -m corridor_ai.reporting.evidence_real [--out presentation]

Sources: İzBB open data portal (İzmir Metropolitan Municipality Open Data License):
vehicle counts, daily speeds, breakdowns and crashes; and the numbers of our own recorded camera
sessions (edge/reports/flows/sessions, no pictures). Every table is also written as CSV.
"""

# ruff: noqa: E501  (captions)

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd

from corridor_ai.common.paths import REPO_ROOT

RAW = REPO_ROOT / "data" / "raw" / "izbb_open"
FILES = {
    "counts": "izmir-ili-arac-sayim-verileri.xlsx",
    "speeds": "ana-arterler-gunluk-hiz-ve-sure-verileri.xlsx",
    "events": "izmir-ili-arizali-kazali-arac-verileri.xlsx",
}
SESSIONS = REPO_ROOT / "edge" / "reports" / "flows" / "sessions"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, SOFT, GRID = "#191919", "#666666", "#e4e6ea"
PORTAL = "İzBB Açık Veri Portalı"
MONTHS = "Oca Şub Mar Nis May Haz Tem Ağu Eyl Eki Kas Ara".split()
DAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
# streets of the study area and its feeders, as spelled in the municipal list
AREA = ["Mürselpaşa Bulvarı", "Yeşildere Caddesi", "Mustafa Kemal Sahil Bulvarı", "Altınyol Caddesi",
        "Konak Tüneli", "Şehitler Caddesi", "Gaziler Caddesi", "Eşrefpaşa Caddesi",
        "Mithatpaşa Caddesi", "Halil Rıfat Paşa Caddesi", "Cumhuriyet Bulvarı",
        "Şair Eşref Bulvarı", "Fevzipaşa Bulvarı", "Gazi Bulvarı"]  # fmt: skip


def hours(t: Any) -> float:
    h, m = str(t).split(":")[:2]
    return int(h) + int(m) / 60


def load(kind: str) -> pd.DataFrame:
    d = pd.read_excel(RAW / FILES[kind])
    d["TARIH"] = pd.to_datetime(d["TARIH"])
    return d


def counts() -> pd.DataFrame:
    """Vehicles per hour, workdays only."""
    d = load("counts")
    d["b"], d["e"] = d["BASLAMA"].map(hours), d["BITIS"].map(hours)
    d["e"] = d["e"].where(~((d["b"] == 19) & (d["EK_SERIT"] == 0)), 20.0)  # end time: see twin v3
    d = d[d["e"] > d["b"]].copy()
    d["vph"] = d["ARAC_SAYISI"] / (d["e"] - d["b"])
    # one row for the normal lanes and one for the reversible extra lane: add them up
    extra = d[d["EK_SERIT"] == 1]
    keys = ["TARIH", "ANA_ARTER_ADI", "ISTIKAMET", "b"]
    total = d[d["EK_SERIT"] == 0].merge(
        extra[[*keys, "e", "vph"]], on=[*keys, "e"], how="left", suffixes=("", "_extra")
    )
    both = total["ANA_ARTER_ADI"] == "Anadolu Caddesi"
    total = total[~both | total["vph_extra"].notna()]
    total["vph"] += total["vph_extra"].fillna(0)
    return total


def style(ax, title: str, ylabel: str = "") -> None:
    ax.set_title(title, loc="left", fontsize=12, color=INK, fontweight="bold")
    ax.set_ylabel(ylabel, fontsize=10, color=SOFT)
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#b8bcc2")
    ax.tick_params(colors=SOFT, labelsize=9, length=0)


class Pack:
    def __init__(self, out: Path) -> None:
        self.fig_dir, self.tab_dir = out / "figures", out / "tables"
        self.fig_dir.mkdir(parents=True, exist_ok=True)
        self.tab_dir.mkdir(parents=True, exist_ok=True)
        self.index: dict[str, str] = {}

    def save(self, fig, stem: str, caption: str, table: pd.DataFrame, source: str) -> None:
        import matplotlib.pyplot as plt

        fig.text(0.01, 0.012, f"Kaynak: {source}", fontsize=8, color=SOFT)
        fig.tight_layout(rect=(0, 0.035, 1, 1))
        fig.savefig(self.fig_dir / f"{stem}.png", dpi=160)
        fig.savefig(self.fig_dir / f"{stem}.svg", metadata={"Date": None})
        plt.close(fig)
        table.to_csv(self.tab_dir / f"{stem}.csv", index=False)
        self.index[stem] = f"{caption} Kaynak: {source}."


def fig_counts(p: Pack, plt) -> None:
    d = counts()
    d = d[(d["TARIH"] >= "2024-01-01") & (d["TARIH"].dt.day_of_week < 5)]
    ways = [("Cumhuriyet Bulvarı", "Fevzipaşa"), ("Cumhuriyet Bulvarı", "Alsancak"),
            ("Anadolu Caddesi", "Konak Merkez"), ("Anadolu Caddesi", "Karşıyaka")]  # fmt: skip
    rows = []
    fig, axes = plt.subplots(1, 4, figsize=(14, 4.4), sharey=True)
    for ax, (street, way) in zip(axes, ways, strict=True):
        g = d[(d["ANA_ARTER_ADI"] == street) & (d["ISTIKAMET"] == way)].groupby(["b", "e"])["vph"]
        q = g.describe(percentiles=[0.25, 0.5, 0.75])
        q = q[q["count"] > 100]
        lab = [f"{int(b):02d}:{round(b % 1 * 60):02d}" for b, _ in q.index]
        ax.bar(lab, q["50%"], width=0.55, color=BLUE)
        ax.errorbar(lab, q["50%"], yerr=[q["50%"] - q["25%"], q["75%"] - q["50%"]], fmt="none",
                    ecolor=INK, elinewidth=1, capsize=3)  # fmt: skip
        for i, v in enumerate(q["75%"]):
            ax.text(i, v + 70, f"{q['50%'].iloc[i]:,.0f}".replace(",", "."), ha="center",
                    fontsize=9, color=INK)  # fmt: skip
        style(ax, f"{street}\n→ {way}", "araç/saat" if ax is axes[0] else "")
        for (b, e), r in q.iterrows():
            rows.append({"cadde": street, "yon": way, "baslangic": b, "bitis": e,
                         "gun": int(r["count"]), "medyan_arac_saat": round(r["50%"]),
                         "q25": round(r["25%"]), "q75": round(r["75%"])})  # fmt: skip
    p.save(fig, "real_counts", "Gerçek araç sayımları, hafta içi, 2024'ten bugüne: medyan ve "
           "çeyrekler. Bölge içinde yalnızca sabah sayım var; akşam sayımı yayımlanmıyor.",
           pd.DataFrame(rows), f"{PORTAL}, İzmir İli Araç Sayım Verileri")  # fmt: skip


def fig_trend(p: Pack, plt) -> None:
    d = counts()
    c = d[(d["ANA_ARTER_ADI"] == "Cumhuriyet Bulvarı") & (d["b"] == 8.5)]
    work = c[c["TARIH"].dt.day_of_week < 5]
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 4.4))
    rows = []
    for way, col in (("Fevzipaşa", BLUE), ("Alsancak", ORANGE)):
        y = work[work["ISTIKAMET"] == way].groupby(work["TARIH"].dt.year)["vph"]
        m = y.median()[y.count() >= 40]
        a.plot(m.index.astype(str), m, color=col, lw=2, marker="o", ms=7)
        a.text(len(m) - 0.85, m.iloc[-1], f"→ {way}", color=INK, fontsize=10, va="center")
        w = c[(c["ISTIKAMET"] == way) & (c["TARIH"] >= "2024-01-01")]
        k = w.groupby(w["TARIH"].dt.day_of_week)["vph"].median()
        k = k[w.groupby(w["TARIH"].dt.day_of_week)["vph"].count() >= 20]
        off = -0.2 if way == "Fevzipaşa" else 0.2
        b.bar([i + off for i in k.index], k, width=0.36, color=col, label=f"→ {way}")
        rows += [{"tur": "yil", "yon": way, "deger": i, "medyan_arac_saat": round(v)}
                 for i, v in m.items()]  # fmt: skip
        rows += [{"tur": "gun", "yon": way, "deger": DAYS[i], "medyan_arac_saat": round(v)}
                 for i, v in k.items()]  # fmt: skip
    a.set_xlim(-0.3, a.get_xlim()[1] + 0.9)
    a.set_ylim(0)
    present = sorted({r["deger"] for r in rows if r["tur"] == "gun"}, key=DAYS.index)
    b.set_xticks([DAYS.index(x) for x in present], present)
    style(a, "Yıllara göre (hafta içi 08:30–09:30)", "araç/saat, medyan")
    style(b, "Haftanın günlerine göre (2024'ten bugüne)")
    b.legend(frameon=False, fontsize=9, loc="upper right", ncols=2)
    b.set_ylim(0, b.get_ylim()[1] * 1.15)
    p.save(fig, "real_counts_trend", "Cumhuriyet Bulvarı'nda gerçek sabah trafiği yıllara ve "
           "günlere göre.", pd.DataFrame(rows),
           f"{PORTAL}, İzmir İli Araç Sayım Verileri")  # fmt: skip


def fig_speeds(p: Pack, plt) -> None:
    d = load("speeds")
    d = d[d["TARIH"].dt.day_of_week < 5]
    d["yol"] = d["BASLAMA"] + " → " + d["BITIS"]
    ways = [("Marina Kavşağı → Konak Pier", "08:15"), ("Marina Kavşağı → Konak Pier", "09:15"),
            ("Konak Pier → Marina Kavşağı", "19:05"), ("Liman C → Nilüfer Kavşağı", "19:05")]  # fmt: skip
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.6), gridspec_kw={"width_ratios": [1.15, 1]})
    rows, labels, data = [], [], []
    recent = d[d["TARIH"] >= "2024-01-01"]
    for way, t in ways:
        s = recent[(recent["yol"] == way) & (recent["SAAT"].astype(str).str[:5] == t)]["HIZ"]
        data.append(s)
        labels.append(f"{way}, {t}")
        rows.append({"yol": way, "saat": t, "gun": len(s), "medyan_kmh": s.median(),
                     "q10": s.quantile(0.1), "q90": s.quantile(0.9)})  # fmt: skip
    ax = axes[0]
    for i, s in enumerate(data):
        ax.plot([s.quantile(0.1), s.quantile(0.9)], [i, i], color="#b9d5f6", lw=9,
                solid_capstyle="round")  # fmt: skip
        ax.plot(s.median(), i, "o", ms=11, color=BLUE, mec="white", mew=2)
        ax.text(s.median(), i - 0.3, f"{s.median():.0f} km/sa", ha="center", fontsize=9, color=INK)
    ax.axvline(50, color=SOFT, lw=1, ls=(0, (4, 3)))
    ax.text(49.5, -0.72, "50 km/sa", fontsize=8, color=SOFT, ha="right")
    ax.set_yticks(range(len(labels)), labels)
    ax.set_ylim(len(labels) - 0.5, -0.9)
    style(ax, "Ölçülen hız (nokta: medyan, çubuk: günlerin %80'i)")
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, 55)
    ax = axes[1]
    s = d[(d["yol"] == "Konak Pier → Marina Kavşağı")]
    m = s[s["TARIH"] >= "2024-01-01"].groupby(s["TARIH"].dt.month)["HIZ"].median()
    ax.plot(m.index, m, color=BLUE, lw=2, marker="o", ms=7)
    ax.set_xticks(range(1, 13), MONTHS)
    ax.set_ylim(0)
    style(ax, "Konak Pier → Marina, 19:05: aylara göre", "km/sa, medyan")
    rows += [{"yol": "Konak Pier → Marina Kavşağı", "saat": "19:05", "gun": MONTHS[int(i) - 1],
              "medyan_kmh": v} for i, v in m.items()]  # fmt: skip
    p.save(fig, "real_speeds", "Belediyenin ölçtüğü hızlar (hafta içi, 2024'ten bugüne). "
           "Akşam sahil yolunda araçlar 28 km/sa ile ilerliyor.", pd.DataFrame(rows),
           f"{PORTAL}, Ana Arterler Günlük Hız ve Süre Verileri")  # fmt: skip


def fig_events(p: Pack, plt) -> None:
    d = load("events")
    d["CADDE"] = d["CADDE"].astype(str).str.strip()
    d = d[d["CADDE"].isin(AREA) & (d["TARIH"] >= "2024-01-01")].copy()
    broken = d["TUR"].astype(str).str.contains("Arıza|Patlak|Yakıt", case=False)
    d["grup"] = broken.map({True: "Arıza", False: "Kaza"})
    t = pd.to_numeric(d["KAZA_ZAMANI"].astype(str).str[:2], errors="coerce")
    months = (d["TARIH"].max() - d["TARIH"].min()).days / 30.44
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.2, 1]})
    by = d.groupby([t, "grup"]).size().unstack(fill_value=0).reindex(range(6, 23), fill_value=0)
    a.bar(by.index, by["Arıza"] / months, width=0.8, color=BLUE, label="Arıza", ec="white")
    a.bar(by.index, by["Kaza"] / months, width=0.8, bottom=by["Arıza"] / months, color=ORANGE,
          label="Kaza", ec="white")  # fmt: skip
    a.set_xticks(range(6, 23, 2), [f"{h:02d}" for h in range(6, 23, 2)])
    style(a, "Günün saatine göre, ayda olay", "olay/ay")
    a.legend(frameon=False, fontsize=9, loc="upper left", ncols=2)
    n = d.groupby(["CADDE", "grup"]).size().unstack(fill_value=0)
    n = (n / months).assign(top=lambda x: x.sum(axis=1)).sort_values("top").tail(9)
    b.barh(n.index, n["Arıza"], color=BLUE, height=0.62, ec="white")
    b.barh(n.index, n["Kaza"], left=n["Arıza"], color=ORANGE, height=0.62, ec="white")
    for i, v in enumerate(n["top"]):
        b.text(v + 0.4, i, f"{v:.0f}" if v >= 1 else f"{v:.1f}", va="center", fontsize=9, color=INK)
    style(b, "Caddeye göre, ayda olay")
    b.grid(axis="x", color=GRID)
    b.grid(axis="y", visible=False)
    table = by.reset_index(names="saat").assign(ay_sayisi=round(months, 1))
    p.save(fig, "real_incidents", "Çalışma alanı ve besleyen yollarda gerçek arıza ve kazalar "
           "(2024'ten bugüne): 'olay' senaryosunun dayanağı.", table,
           f"{PORTAL}, İzmir İli Arızalı, Kazalı Araç Verileri")  # fmt: skip


def fig_camera(p: Pack, plt) -> None:
    """Flow and queue per minute of every recorded Tekel session."""
    sessions = [json.loads(f.read_text("utf-8")) for f in sorted(SESSIONS.glob("*.json"))
                if not f.name.endswith(".replay.json")]  # fmt: skip
    others = [s for s in sessions if s.get("camera_id") != "tekel-meydani"]
    sessions = [s for s in sessions if "bins" in s and s not in others]
    full = {s["session"]: sum(b["coverage"] >= 0.9 for b in s["bins"]) for s in sessions}
    sessions = [
        s for s in sessions if full[s["session"]] >= 5
    ]  # the cut-off one of 24 December, 16:10
    if others:
        fig_other_cameras(p, plt, others)
    if not sessions:
        return
    fig, axes = plt.subplots(2, len(sessions), figsize=(max(6.5, 5.2 * len(sessions)), 6),
                             squeeze=False, sharey="row")  # fmt: skip
    rows = []
    for k, s in enumerate(sessions):
        full = [b for b in s["bins"] if b["coverage"] >= 0.9]
        x = [b["start_local"][11:16] for b in full]
        flow = [sum(v["inbound"] for v in b["lanes"].values()) for b in full]
        queue = [max(v["mean_queue_m"] for v in b["lanes"].values()) for b in full]
        for ax, y, title in (
            (axes[0][k], flow, "sayılan araç/dk"),
            (axes[1][k], queue, "kuyruk, m"),
        ):
            ax.plot(range(len(x)), y, color=BLUE, lw=2)
            step = max(1, len(x) // 6)
            ax.set_xticks(range(0, len(x), step), x[::step])
            style(ax, f"{full[0]['start_local'][:10]}, {s['camera_id']}: {title}")
        rows += [{"oturum": s["session"], "dakika": b["start_local"], "sayilan_arac": f,
                  "kuyruk_m": q} for b, f, q in zip(full, flow, queue, strict=True)]  # fmt: skip
    for row in axes:  # after every session is drawn: the row shares its scale
        row[0].set_ylim(0, 1.08 * max(line.get_ydata().max() for ax in row for line in ax.lines))
    p.save(fig, "real_camera", "Tekel Meydanı kamerasından otomatik sayım (gerçek görüntü, "
           "yalnızca sayılar). Elle sayıma göre öğlen araçların bir kısmı kaçıyor, zirvede bekleyen araçlar iki kez sayılabiliyor.",
           pd.DataFrame(rows), "kayıtlı kamera oturumları, edge/reports/flows")  # fmt: skip


ROADS = {"toward": "kameraya doğru", "away": "kameradan uzağa", "left_arm": "sol kol", "right_arm": "sağ kol",
         "front": "öndeki yol", "near": "öndeki yol", "avenue_out": "cadde, uzağa", "avenue_in": "cadde, kameraya doğru",
         "queue": "kuyruklu yaklaşım", "left_exit": "sol çıkış", "slip": "sol yol", "middle": "orta yol", "right": "sağ yol"}  # fmt: skip
CHECKED = {("altinyol", "toward"), ("murselpasa-bulvari", "slip"), ("murselpasa-bulvari", "middle"),
           ("kostence-koprusu-kavsagi", "away"), ("cumhuriyet-meydani", "right_arm"),
           ("konak-dis-hastanesi", "near"), ("marina-kavsagi", "front")}  # fmt: skip
CAMERAS = {"altinyol": "Altınyol", "murselpasa-bulvari": "Mürselpaşa Blv.",
           "yesildere-caddesi": "Yeşildere Cd.", "kostence-koprusu-kavsagi": "Köstence Köprüsü",
           "cumhuriyet-meydani": "Cumhuriyet Meydanı",
           "konak-dis-hastanesi": "Konak Diş Hast.", "marina-kavsagi": "Marina Kavşağı"}  # fmt: skip


def fig_other_cameras(p: Pack, plt, sessions: list[dict]) -> None:
    """Vehicles per hour of the ten-minute sessions; dark = one minute checked by hand."""
    rows = []
    for s in sessions:
        if s["camera_id"] not in CAMERAS:  # Tepecik: its count is not usable (camera_review.yaml)
            continue
        seconds = sum(b["coverage"] * 60 for b in s["bins"])
        for lane in s["bins"][0]["lanes"]:
            n = sum(b["lanes"][lane]["inbound"] for b in s["bins"])
            rows.append({"kamera": CAMERAS[s["camera_id"]], "yol": ROADS[lane], "arac": n,
                         "gozlenen_s": round(seconds), "arac_saat": round(n * 3600 / seconds),
                         "elle_kontrol": (s["camera_id"], lane) in CHECKED,
                         "baslangic": s["bins"][0]["start_local"]})  # fmt: skip
    t = pd.DataFrame(rows).sort_values("arac_saat")
    fig, ax = plt.subplots(figsize=(8.6, 5.6))
    ax.barh(
        range(len(t)), t["arac_saat"], color=[BLUE if c else "#a9c1e8" for c in t["elle_kontrol"]]
    )
    ax.set_yticks(range(len(t)), [f"{a}, {b}" for a, b in zip(t["kamera"], t["yol"], strict=True)])
    for i, v in enumerate(t["arac_saat"]):
        ax.text(v + 40, i, f"{v:,}".replace(",", "."), va="center", fontsize=9, color=INK)
    style(ax, "Araç/saat, 10 dk kayıt (koyu: elle kontrol edildi)")
    ax.grid(axis="x", color=GRID)
    ax.grid(axis="y", visible=False)
    p.save(fig, "real_cameras_new", "Yedi kameranın 24.12.2026 kayıtlarından otomatik sayım. Koyu çubukların "
           "yaklaşık bir dakikası elle sayılarak kontrol edildi (yapay zekâ asistanı, kişi değil).",
           t, "kayıtlı kamera oturumları, edge/reports/flows")  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=REPO_ROOT / "presentation")
    args = ap.parse_args(argv)
    plt.rcParams.update({"font.family": "DejaVu Sans", "svg.hashsalt": "evidence"})
    p = Pack(args.out)
    for f in (fig_counts, fig_trend, fig_speeds, fig_events, fig_camera):
        f(p, plt)
    (args.out / "figures" / "real_data.json").write_text(
        json.dumps(p.index, indent=1, ensure_ascii=False), "utf-8"
    )
    print("written", *p.index)


if __name__ == "__main__":
    main()
