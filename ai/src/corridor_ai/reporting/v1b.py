"""Report v0.3 data on osm_corridor_v1: the 302 rerun, the calibrated morning peaks, and the
IPPO stall probe. Reads only the merged outputs in ai/runs/ (no simulation)."""

# ruff: noqa: E501  (bilingual report prose and header tables; splitting hurts reading)

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from corridor_ai.common.paths import RUNS_DIR
from corridor_ai.reporting import figures as F
from corridor_ai.reporting.data import (
    RECOVERY_BOUND_S,
    episodes,
    eval_results,
    load_corridor,
    name,
    pct,
    wilcoxon_p,
)
from corridor_ai.reporting.doc import Col, Doc, Table, fmt_p
from corridor_ai.reporting.tables import PH, SIG_COLS, metric_cols, metric_rows, sig_rows

FX = "osm_corridor_v1"
TAG = "v1b"
EM = RUNS_DIR / "emergency" / FX
PEAKS = ("am_peak", "am_peak_stress")
VARIANTS = ("noyield", "yield")
LIGHTS = ("six", "corridor")
SCALES_302 = (1.0, 1.5)
# report label -> member controllers (one scenario seed may have up to 3 policies)
GROUPS = {"fixed_time": ["fixed_time"], "webster": ["webster"],
          "dqn": ["dqn_s0", "dqn_s1", "dqn_s2"], "ippo": ["ippo_s0", "ippo_s1", "ippo_s2"]}  # fmt: skip
SIX = ("alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier")


def run_dir(variant: str, lights: str) -> Path:
    return EM / f"{TAG}_302_{variant}_{lights}" / "final"


def load_302() -> dict[tuple[str, str], dict[str, pd.DataFrame]]:
    return {(v, li): load_corridor(run_dir(v, li)) for v in VARIANTS for li in LIGHTS}


def _pairs(data: dict, members: list[str], scale: float) -> pd.DataFrame:
    """One row per (policy, scenario seed) with both runs present: EV mean/median transit."""
    ev = data["ev_trips"]
    ev = ev[ev.controller.isin(members) & np.isclose(ev.scale, scale)]
    g = ev.groupby(["controller", "seed", "run"]).duration_s
    out = pd.concat({"mean": g.mean(), "n": g.size()}, axis=1).unstack("run").dropna()
    return out


def row_302(data: dict, label: str, scale: float, keep: set | None = None) -> dict:
    """302 KPIs for one base controller, pooled over its policies, on matched pairs only.

    ``keep``: restrict to these (policy, seed) pairs (e.g. those present in both light sets).
    The Wilcoxon test runs over scenario seeds (policies averaged per seed), so three policies
    on the same seed do not count as three samples."""
    mem = GROUPS[label]
    ev, runs, rec = data["ev_trips"], data["runs"], data["recoveries"]

    def sel(d: pd.DataFrame) -> pd.DataFrame:
        return d[d.controller.isin(mem) & np.isclose(d.scale, scale)]

    ev, runs, rec = sel(ev), sel(runs), sel(rec)
    pairs = set(map(tuple, _pairs(data, mem, scale).index))
    if keep is not None:
        pairs &= keep

    def key(d: pd.DataFrame) -> pd.Series:
        return pd.Series(list(zip(d.controller, d.seed, strict=True)), index=d.index)

    ev = ev[key(ev).isin(pairs)]
    runs = runs[key(runs).isin(pairs)]
    rec = rec[key(rec).isin(pairs)] if len(rec) else rec
    base = ev[ev.run == "base"].duration_s.to_numpy(float)
    pre = ev[ev.run == "preempt"].duration_s.to_numpy(float)
    per = ev.groupby(["seed", "run"]).duration_s.mean().unstack("run")
    pr = runs.pivot_table(index=["controller", "seed"], columns="preempt",
                          values=["gridlocked", "non_ev_travel_s", "non_ev_waiting_s"],
                          aggfunc="first")  # fmt: skip
    glb, glp = pr[("gridlocked", False)].astype(bool), pr[("gridlocked", True)].astype(bool)
    done = rec.recovery_s.dropna().to_numpy(float) if len(rec) else np.array([])
    six = rec[rec.intersection_id.isin(SIX)] if len(rec) else rec
    six_done = six.recovery_s.dropna().to_numpy(float) if len(six) else np.array([])
    med_b, med_p = float(np.median(base)), float(np.median(pre))
    return {
        "label": label, "scale": scale, "pairs": len(pairs),
        "scenario_seeds": int(per.dropna().shape[0]),
        "evs": int(len(base)), "base_median_s": med_b, "pre_median_s": med_p,
        "improvement_median_pct": 100 * (1 - med_p / med_b),
        "improvement_mean_pct": 100 * (1 - pre.mean() / base.mean()),
        "p": wilcoxon_p(per["base"], per["preempt"]),
        "meets_50": bool(100 * (1 - med_p / med_b) >= 50),
        "releases": int(len(rec)),
        "recovered_share_pct": 100 * (done <= RECOVERY_BOUND_S).sum() / max(len(rec), 1),
        "recovered_six_pct": 100 * (six_done <= RECOVERY_BOUND_S).sum() / max(len(six), 1),
        "censored": int(len(rec) - len(done)),
        "recovery_median_s": float(np.median(done)) if len(done) else np.nan,
        "recovery_p90_s": float(np.percentile(done, 90)) if len(done) else np.nan,
        "non_ev_travel_delta_pct": pct(pr[("non_ev_travel_s", False)].mean(),
                                       pr[("non_ev_travel_s", True)].mean()),  # fmt: skip
        "non_ev_waiting_delta_pct": pct(pr[("non_ev_waiting_s", False)].mean(),
                                        pr[("non_ev_waiting_s", True)].mean()),  # fmt: skip
        "gridlocked_base": int(glb.sum()), "gridlocked_pre": int(glp.sum()),
        "induced_gridlocks": int((glp & ~glb).sum()),
        "safety_violations": int(runs.safety_violations.sum()), "drift": int(runs.drift.sum()),
    }  # fmt: skip


def rows_302(D: dict) -> list[dict]:
    """Every variant x light set x demand x base controller, each on its own complete pairs."""
    out = []
    for (v, li), data in D.items():
        for sc in SCALES_302:
            for lab in GROUPS:
                out.append({"variant": v, "lights": li} | row_302(data, lab, sc))
    return out


def missing_rows(D: dict) -> list[dict]:
    """Pairs lost to SUMO crashes per condition (expected: 10 seeds x policies)."""
    out = []
    for (v, li), data in D.items():
        for sc in SCALES_302:
            for lab, mem in GROUPS.items():
                have = set(map(tuple, _pairs(data, mem, sc).index))
                exp = {(m, s) for m in mem for s in range(1000, 1010)}
                lost = sorted(exp - have)
                out.append({"variant": v, "lights": li, "scale": sc, "label": lab,
                            "expected": len(exp), "present": len(have & exp),
                            "missing": len(lost),
                            "lost": ", ".join(f"{m} {s}" for m, s in lost)})  # fmt: skip
    return out


def extension_rows(D: dict) -> list[dict]:
    """6 -> 11 lights on the pairs present in both light sets (identical baselines)."""
    out = []
    for v in VARIANTS:
        six, cor = D[(v, "six")], D[(v, "corridor")]
        for sc in SCALES_302:
            for lab, mem in GROUPS.items():
                ps, pc = _pairs(six, mem, sc), _pairs(cor, mem, sc)
                both = sorted(set(map(tuple, ps.index)) & set(map(tuple, pc.index)))
                if not both:  # no run of this controller in one of the settings
                    continue
                # the baseline does not depend on the light set, so it must be identical; in the
                # yield variant a few are not (SUMO sublane model): those pairs are dropped
                same = np.isclose(ps.loc[both, ("mean", "base")].to_numpy(),
                                  pc.loc[both, ("mean", "base")].to_numpy())  # fmt: skip
                idx = [k for k, s in zip(both, same, strict=True) if s]
                keep = set(idx)
                a, b = row_302(six, lab, sc, keep), row_302(cor, lab, sc, keep)
                # per scenario seed: mean EV transit with the green wave, six vs eleven lights
                ms = ps.loc[idx, ("mean", "preempt")].groupby(level="seed").mean()
                mc = pc.loc[idx, ("mean", "preempt")].groupby(level="seed").mean()
                out.append({"variant": v, "scale": sc, "label": lab, "pairs": len(keep),
                            "base_differs": len(both) - len(keep), "base_median_s": a["base_median_s"],
                            "six_pre_median_s": a["pre_median_s"],
                            "cor_pre_median_s": b["pre_median_s"],
                            "six_imp": a["improvement_median_pct"],
                            "cor_imp": b["improvement_median_pct"],
                            "gain_pp": b["improvement_median_pct"] - a["improvement_median_pct"],
                            "p": wilcoxon_p(ms, mc), "wins": int((mc < ms).sum()),
                            "n": len(ms)})  # fmt: skip
    return out


# ------------------------------------------------------------------ morning peaks
def load_peaks() -> pd.DataFrame:
    return pd.concat(
        [eval_results(RUNS_DIR / "eval" / f"{FX}_{p}" / f"{TAG}_final").assign(peak=p)
         for p in PEAKS], ignore_index=True)  # fmt: skip


# ------------------------------------------------------------------ IPPO stall probe
def probe_dirs() -> list[Path]:
    return sorted((RUNS_DIR / "ppo_ippo" / f"{FX}_am_peak_stress").glob(f"{TAG}_probe_ppo_seed*"))


def probe_rows() -> list[dict]:
    """Share of PPO updates that vanished (KL < 1e-4): v0 and v1 training vs the stress probe."""
    base = RUNS_DIR / "ppo_ippo"
    sets = {
        "osm_corridor (v0), first 60 episodes": sorted((base / "osm_corridor").glob("ippo1h_seed*")),
        "osm_corridor_v1, first 60 episodes": sorted((base / FX).glob("v1six_ppo_seed*")),
        "am_peak_stress probe, 60 episodes": probe_dirs(),
    }  # fmt: skip
    out = []
    for label, dirs in sets.items():
        for d in dirs:
            e = episodes(d).head(60)
            out.append({"Training": label, "Run": d.name, "Episodes": len(e),
                        "scale_min": float(e.scale.min()), "scale_max": float(e.scale.max()),
                        "kl": 100 * float((e.approx_kl < 1e-4).mean()),
                        "kl_median": float(e.approx_kl.median()),
                        "tp": float(e.sim_teleports.mean()),
                        "ent0": float(e.entropy.head(5).mean()),
                        "ent1": float(e.entropy.tail(5).mean()),
                        "ret0": float(e.return_mean.head(10).mean()),
                        "ret1": float(e.return_mean.tail(10).mean()),
                        "w0": float(e.sim_mean_waiting_time_s.head(10).mean()),
                        "w1": float(e.sim_mean_waiting_time_s.tail(10).mean())})  # fmt: skip
    return out


# ======================================================================= report sections
PEAK_FX = {p: f"{FX}_{p}" for p in PEAKS}
MAIN = ["fixed_time", "webster", "ippo_mean", "dqn_mean"]
SRC_302 = f"ai/runs/emergency/{FX}/{TAG}_302_{{noyield,yield}}_{{six,corridor}}/final/"
SRC_PEAK = f"ai/runs/eval/{FX}_{{am_peak,am_peak_stress}}/{TAG}_final/results.csv"
LIGHT_TXT = {
    "six": ("6 (pilots)", "6 (pilot)"),
    "corridor": ("11 (whole route)", "11 (tüm güzergâh)"),
}
VAR_TXT = {"noyield": "no-yield", "yield": "yield"}
N_LIGHTS = {"six": 6, "corridor": 11}
TR_NAME = {"fixed_time": "sabit süreli", "webster": "Webster", "dqn": "DQN", "ippo": "IPPO"}


def _yn(b: bool) -> str:
    return "yes" if b else "no"


def sec_peaks(doc: Doc, facts: dict, figdir: Path) -> None:
    P = load_peaks()
    P = P[P.controller.isin(MAIN)]
    facts["peaks"] = P
    doc.h(3, "4.7 Calibrated morning peaks (new in v0.3)",
          "4.7 Kalibre sabah zirveleri (v0.3'te yeni)")  # fmt: skip
    rows = metric_rows(P, MAIN)
    for r in rows:
        s = P[(P.fixture == r["fixture"]) & (P.controller == r["controller"])]
        r["not_inserted"] = float(s.not_inserted.mean())
    ni = {r["fixture"]: r["not_inserted"] for r in rows if r["controller"] == "fixed_time"}
    sig = sig_rows(P, MAIN[1:], ["fixed_time", "webster"])
    facts["peak_sig"] = sig
    g = {(r["fixture"], r["controller"], r["vs"]): r for r in sig}
    d1, d2 = (g[(PEAK_FX[p], "dqn_mean", "Fixed-time")] for p in PEAKS)
    i1, i2 = (g[(PEAK_FX[p], "ippo_mean", "Fixed-time")] for p in PEAKS)
    doc.p(
        "The two calibrated scenarios add an IZUM-based top-up on Fevzi Paşa Blv. and Cumhuriyet "
        "Blv.: `am_peak` = 07:30–08:30, `am_peak_stress` = the busiest hour, 08:30–09:30. Same "
        "trained v1 policies (trained on the placeholder demand only), demand 1.0, 10 held-out "
        "seeds, 1 h after warm-up. **The boundary entries are the bottleneck**: about "
        f"{ni[PEAK_FX['am_peak']]:,.0f} (am_peak) and {ni[PEAK_FX['am_peak_stress']]:,.0f} "
        "(stress) vehicles are still waiting to enter after 1 h under every controller, and the "
        "means below do not include them. No signal plan inside the corridor can change that, so "
        "the controllers differ by only a few per cent.",
        "İki kalibre senaryo Fevzi Paşa Blv. ve Cumhuriyet Blv.'ye İZUM tabanlı ek talep ekler: "
        "`am_peak` = 07:30–08:30, `am_peak_stress` = en yoğun saat, 08:30–09:30. Aynı eğitilmiş "
        "v1 politikaları (yalnız yer tutucu talepte eğitildi), talep 1.0, görülmemiş 10 tohum, "
        "ısınmadan sonra 1 sa. **Darboğaz ağın sınır girişleri**: her kontrolcüde 1 sa sonunda "
        f"yaklaşık {ni[PEAK_FX['am_peak']]:,.0f} (am_peak) ve "
        f"{ni[PEAK_FX['am_peak_stress']]:,.0f} (stres) araç hâlâ ağa girmeyi bekliyor ve aşağıdaki "
        "ortalamalar bunları içermiyor. Koridor içindeki hiçbir sinyal planı bunu değiştiremez; "
        "bu yüzden kontrolcüler arasındaki fark yalnızca birkaç yüzde.")  # fmt: skip
    cols = metric_cols(True, ["mean_waiting_time_s", "mean_travel_time_s", "arrived",
                              "teleports"])  # fmt: skip
    cols.insert(-1, Col("not_inserted", "Not inserted at end (veh)", "{:.0f}", "min"))
    doc.table(Table(
        "V5_peak_metrics", ("Morning peaks: traffic per controller (10 seeds, 1 h, demand 1.0)",
                            "Sabah zirveleri: kontrolcüye göre trafik (10 tohum, 1 sa, talep 1.0)"),
        ("IPPO and DQN = per-seed mean of the 3 v1 policies; mean ± 95 % CI; 'not inserted' = "
         "vehicles still queueing outside a full entry at the end of the hour.",
         "IPPO ve DQN = 3 v1 politikasının tohum bazında ortalaması; ortalama ± %95 GA; "
         "'girmeyen' = saat sonunda dolu bir girişin dışında hâlâ bekleyen araçlar."),
        (f"DQN waits less than fixed-time ({d1['dw']:+.1f} % in am_peak, {d2['dw']:+.1f} % in the "
         f"stress hour, where Webster does as well); IPPO is no better than fixed-time ({i1['dw']:+.1f} %, {i2['dw']:+.1f} %). "
         "Teleports stay near 1 per run: the network does not gridlock.",
         f"DQN sabit süreliden az bekletiyor (am_peak'te %{d1['dw']:+.1f}, stres saatinde "
         f"%{d2['dw']:+.1f}; stres saatinde Webster da aynı düzeyde); IPPO sabit süreliden iyi değil (%{i1['dw']:+.1f}, "
         f"%{i2['dw']:+.1f}). Işınlanma koşu başına 1 civarında kalıyor: ağ kilitlenmiyor."),
        [SRC_PEAK], rows, cols, group="group"))  # fmt: skip
    doc.table(Table(
        "V6_peak_significance", ("Morning peaks: paired comparison vs fixed-time and Webster",
                                 "Sabah zirveleri: sabit süreli ve Webster'a karşı eşleştirilmiş "
                                 "karşılaştırma"),
        ("Δ = change of the mean (negative = better); * = Wilcoxon p < 0.05 over 10 seeds; "
         "not corrected for multiple comparisons.",
         "Δ = ortalamadaki değişim (negatif = daha iyi); * = 10 tohumda Wilcoxon p < 0.05; çoklu "
         "karşılaştırma düzeltmesi yok."),
        ("DQN is significantly better than fixed-time in travel time in both hours, but not "
         "better than Webster. IPPO is significantly worse than fixed-time and Webster in travel "
         "time: a small loss (about 1.5–3 %), not a collapse.",
         "DQN yolculuk süresinde iki saatte de sabit süreliden anlamlı olarak iyi, ama "
         "Webster'dan iyi değil. IPPO yolculuk süresinde sabit süreli ve Webster'dan anlamlı "
         "olarak kötü: küçük bir kayıp (yaklaşık %1.5–3), çöküş değil."),
        [SRC_PEAK], sig, SIG_COLS))  # fmt: skip
    doc.figure("F21_peak_waiting", F.waiting_bars(
        P, MAIN, figdir / "F21_peak_waiting.png",
        "Mean waiting time in the calibrated morning peaks (10 seeds, 1 h)"),
        ("Mean waiting time per vehicle ± 95 % CI in the two calibrated morning peaks; vehicles "
         "that never entered are not included. " + PH[0],
         "İki kalibre sabah zirvesinde araç başına ortalama bekleme ± %95 GA; ağa hiç "
         "giremeyen araçlar dahil değil. " + PH[1]))  # fmt: skip


def sec_probe(doc: Doc, facts: dict) -> None:
    rows = probe_rows()
    facts["probe"] = rows
    by = {}
    for r in rows:
        by.setdefault(r["Training"], []).append(r)
    old = by["osm_corridor (v0), first 60 episodes"]
    new = by["am_peak_stress probe, 60 episodes"]
    n_new = sum(r["Episodes"] for r in new)
    n_stall = round(sum(r["kl"] * r["Episodes"] / 100 for r in new))
    doc.h(3, "4.8 Does IPPO stop learning in heavy jams? (new in v0.3)",
          "4.8 IPPO yoğun tıkanıklıkta öğrenmeyi bırakıyor mu? (v0.3'te yeni)")  # fmt: skip
    doc.p(
        "On the old network IPPO's updates vanished (KL < 1e-4) once the network jammed. To test "
        "whether this returns on v1 under heavy demand, IPPO was trained from scratch on "
        "`am_peak_stress` with the v1 settings: 3 seeds × 60 episodes of 1 h (demand fixed at "
        "1.0). On the old network the problem showed within the first 60 episodes, so they are "
        "compared like for like. These probe policies are not evaluated or used further.",
        "Eski ağda ağ kilitlenince IPPO'nun güncellemeleri kayboluyordu (KL < 1e-4). Bunun v1'de "
        "yoğun talepte geri gelip gelmediğini sınamak için IPPO, v1 ayarlarıyla `am_peak_stress` "
        "üzerinde sıfırdan eğitildi: 3 tohum × 1 sa'lik 60 bölüm (talep 1.0'da sabit). Eski ağda "
        "sorun ilk 60 bölümde görülüyordu; bu yüzden aynı aralık karşılaştırılıyor. Bu deneme "
        "politikaları değerlendirilmedi ve başka yerde kullanılmıyor.")  # fmt: skip
    doc.table(Table(
        "V7_ippo_stress_probe", ("IPPO training: old network vs v1 vs the stress peak",
                                 "IPPO eğitimi: eski ağ, v1 ve stres zirvesi"),
        ("First 60 training episodes of each run; 'Share KL < 1e-4' = episodes in which the "
         "policy practically did not change.",
         "Her koşunun ilk 60 eğitim bölümü; 'KL < 1e-4 payı' = politikanın pratikte değişmediği "
         "bölümler."),
        (f"Stress-peak episodes that stalled: {n_stall} of {n_new} (old network, first 60 "
         f"episodes: {min(r['kl'] for r in old):.0f}–{max(r['kl'] for r in old):.0f} %), with "
         "about 1 teleport per episode instead of about 90. The return improves as on "
         "normal v1 training, but the waiting time does not fall: under this demand there is "
         "little for the signals to win.",
         f"Stres zirvesinde duran bölüm: {n_stall} (toplam: {n_new}; eski ağ, ilk 60 bölüm: "
         f"%{min(r['kl'] for r in old):.0f}–{max(r['kl'] for r in old):.0f}); bölüm başına ışınlanma 90 civarı yerine 1 civarında. "
         "Ödül normal v1 eğitimindeki gibi iyileşiyor, ama bekleme düşmüyor: bu talepte "
         "sinyallerin kazanabileceği pay küçük."),
        ["ai/runs/ppo_ippo/{osm_corridor/ippo1h,osm_corridor_v1/v1six_ppo,"
         f"{FX}_am_peak_stress/{TAG}_probe_ppo}}_seed*/episodes.csv"], rows,
        [Col("Training", "Training"), Col("Run", "Run"),
         Col("scale_min", "Demand", lambda r: f"{r['scale_min']:.2f}–{r['scale_max']:.2f}"),
         Col("kl", "Share KL < 1e-4 (%)", "{:.0f}"),
         Col("kl_median", "Median KL", "{:.5f}"),
         Col("tp", "Mean teleports", "{:.1f}"),
         Col("ent0", "Entropy, first → last 5", lambda r: f"{r['ent0']:.2f} → {r['ent1']:.2f}"),
         Col("ret0", "Return, first → last 10", lambda r: f"{r['ret0']:.0f} → {r['ret1']:.0f}"),
         Col("w0", "Waiting (s), first → last 10",
             lambda r: f"{r['w0']:.0f} → {r['w1']:.0f}")]))  # fmt: skip


E_COLS = [
    Col("variant", "Variant", lambda r: VAR_TXT[r["variant"]]),
    Col("lights", "Green-wave lights", lambda r: LIGHT_TXT[r["lights"]][0]),
    Col("scale", "Demand", "{:.1f}"),
    Col("Controller", "Base controller"),
    Col("pairs", "Pairs"),
    Col("base_median_s", "EV median base (s)", "{:.0f}"),
    Col("pre_median_s", "EV median preempt (s)", "{:.0f}", "min"),
    Col("improvement_median_pct", "Improvement (median, %)", "{:.1f}", "max"),
    Col("p", "Wilcoxon p", lambda r: fmt_p(r["p"])),
    Col("meets_50", "≥ 50 %?", lambda r: _yn(r["meets_50"])),
    Col("recovered_share_pct", "Recovered ≤ 180 s (%)", "{:.0f}", "max"),
    Col("recovered_six_pct", "Recovered ≤ 180 s, six pilots (%)", "{:.0f}", "max"),
    Col("censored", "Censored releases"),
    Col("non_ev_waiting_delta_pct", "Non-EV waiting Δ (%)", "{:+.1f}", "min"),
    Col("gl", "Gridlocked runs base / preempt",
        lambda r: f"{r['gridlocked_base']} / {r['gridlocked_pre']}"),
    Col("induced_gridlocks", "Induced gridlocks", "{}", "min"),
    Col("safety_violations", "Safety violations"),
]  # fmt: skip


def improvement_bars(rows: list[dict], path: Path) -> Path:
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=F.SIZE, sharey=True)
    labels = list(GROUPS)
    for ax, v in zip(axes, VARIANTS, strict=True):
        for k, (li, hatch) in enumerate((("six", ""), ("corridor", "//"))):
            vals = [next(r["improvement_median_pct"] for r in rows if r["variant"] == v
                         and r["lights"] == li and r["label"] == lab and r["scale"] == sc)
                    for sc in SCALES_302 for lab in labels]  # fmt: skip
            pos = np.array(
                [i * (len(labels) + 1) + j for i in range(2) for j in range(len(labels))]
            )
            ax.bar(pos + (k - 0.5) * 0.4, vals, 0.4, hatch=hatch, edgecolor="black", linewidth=0.6,
                   color=[F.COLORS.get(f"{lab}_mean", F.COLORS.get(lab, "#333"))
                          for _ in SCALES_302 for lab in labels],
                   label=("6 lights (pilots)", "11 lights (whole route)")[k])  # fmt: skip
            for p_, val in zip(pos + (k - 0.5) * 0.4, vals, strict=True):
                ax.text(p_, val + 0.6, f"{val:.0f}", ha="center", fontsize=11)
        ticks = [i * (len(labels) + 1) + j for i in range(2) for j in range(len(labels))]
        ax.set_xticks(ticks, [F.SHORT.get(f"{lab}_mean", F.SHORT.get(lab, lab)) for _ in SCALES_302
                              for lab in labels], rotation=30, ha="right",
                      rotation_mode="anchor")  # fmt: skip
        for i, sc in enumerate(SCALES_302):
            ax.text(i * (len(labels) + 1) + 1.5, -9, f"demand {sc:.1f}", ha="center",
                    fontsize=13, transform=ax.transData)  # fmt: skip
        ax.axhline(50, color=F.PRE, ls="--", lw=1.5)
        ax.text(ticks[-1] + 0.5, 51, "target 50 %", ha="right", color=F.PRE, fontsize=12)
        ax.set_title({"noyield": "Drivers do not yield", "yield": "Drivers yield (bluelight)"}[v])
        ax.set_ylim(0, 58)
    axes[0].set_ylabel("EV transit improvement, median (%)")
    axes[0].legend(loc="upper left")
    fig.suptitle("Emergency green wave on osm_corridor_v1: 6 vs 11 lights", fontweight="bold")
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    return F._save(fig, path, F.FOOT + "  Hatched = green wave on all 11 lights of the route; "
                   "10 seeds × 10 EVs per bar (learned: 3 policies).")  # fmt: skip


def sec_302_v1(doc: Doc, facts: dict, figdir: Path) -> None:
    D = load_302()
    rows = rows_302(D)
    for r in rows:
        r["Controller"] = name(r["label"])
        r["group"] = f"{r['variant']}{r['lights']}{r['scale']}"
    ext = extension_rows(D)
    miss = missing_rows(D)
    facts["302v1"], facts["302v1_ext"], facts["302v1_miss"] = rows, ext, miss
    f = {(r["variant"], r["lights"], r["scale"], r["label"]): r for r in rows}
    fc = [f[("noyield", "corridor", s, "fixed_time")]["improvement_median_pct"] for s in SCALES_302]
    dc = [f[("noyield", "corridor", s, "dqn")]["improvement_median_pct"] for s in SCALES_302]
    fs = [f[("noyield", "six", s, "fixed_time")]["improvement_median_pct"] for s in SCALES_302]
    b = max(rows, key=lambda r: r["improvement_median_pct"])
    best = b["improvement_median_pct"]
    n50 = sum(r["meets_50"] for r in rows)
    gains = [r["gain_pp"] for r in ext]
    n_runs = sum(2 * r["pairs"] for r in rows)
    induced = sum(r["induced_gridlocks"] for r in rows)
    viol = sum(r["safety_violations"] + r["drift"] for r in rows)
    lost = sum(r["missing"] for r in miss)
    facts["302v1_sum"] = {"fc": fc, "dc": dc, "fs": fs, "best": best, "gains": gains,
                          "runs": n_runs, "induced": induced, "viol": viol, "lost": lost}  # fmt: skip
    doc.h(3, "5.5 302 on osm_corridor_v1 with the v1 policies (new in v0.3)",
          "5.5 v1 politikalarıyla osm_corridor_v1'de 302 (v0.3'te yeni)")  # fmt: skip
    doc.p(
        "Same method as 5.2: 10 EVs per 1-h run on the 3.54 km KPI route (free-flow time "
        "196 s), held-out seeds 1000–1009, every preemption run paired with the same run "
        "without preemption. Base controllers: fixed-time, Webster, DQN and IPPO (3 v1 policies "
        "each). **Green-wave lights:** '6' = the six pilot intersections, as before; '11' = every "
        "light on the route. The base controller always drives the same six lights (the v1 "
        "policies are trained for six), and the other five run their fixed-time plan between "
        "preemptions, so the baseline run is identical in both settings and the difference is "
        "the longer green wave alone. Wilcoxon tests run over the 10 scenario seeds (policies "
        "averaged per seed).",
        "Yöntem 5.2 ile aynı: 3.54 km'lik KPI güzergâhında (serbest akış süresi 196 sn) 1 sa'lik "
        "koşu başına 10 AA, görülmemiş 1000–1009 tohumları, her öncelikli koşu öncelik olmadan "
        "aynı koşuyla eşleştirildi. Temel kontrolcüler: sabit süreli, Webster, DQN ve IPPO "
        "(her biri 3 v1 politikası). **Yeşil dalga ışıkları:** '6' = önceki gibi altı pilot "
        "kavşak; '11' = güzergâhtaki tüm ışıklar. Temel kontrolcü her zaman aynı altı ışığı "
        "yönetiyor (v1 politikaları altı ışık için eğitildi); diğer beş ışık öncelikler "
        "arasında sabit süreli planında çalışıyor. Böylece önceliksiz koşu iki ayarda da aynı ve "
        "fark yalnızca daha uzun yeşil dalgadan geliyor. Wilcoxon testleri 10 senaryo tohumu "
        "üzerinden (tohum başına politikaların ortalaması).")  # fmt: skip
    doc.table(Table(
        "E5_302_v1", ("302 on osm_corridor_v1: EV transit, recovery, gridlocks and safety",
                      "osm_corridor_v1'de 302: AA geçişi, toparlanma, kilitlenme ve güvenlik"),
        ("Improvement = 1 − median(preempt)/median(base) over all EVs of the matched pairs; "
         "'Pairs' = (policy, seed) pairs with both runs (SUMO crashes excluded, Table E7); "
         "recovery is shown for every pre-cleared light and for the six pilots only.",
         "İyileşme = eşleşmiş çiftlerdeki tüm AA'lar üzerinden 1 − medyan(öncelikli)/"
         "medyan(önceliksiz); 'Çift' = iki koşusu da olan (politika, tohum) çiftleri (SUMO "
         "çökmeleri hariç, Tablo E7); toparlanma her ön-temizlenen ışık ve yalnız altı pilot "
         "için verildi."),
        (f"**50 % is reached in {n50} of the {len(rows)} conditions**; the best is {best:.1f} % "
         f"({name(b['label'])} base, green wave on {N_LIGHTS[b['lights']]} lights, demand {b['scale']:.1f}, "
         f"{VAR_TXT[b['variant']]}). Against DQN: "
         f"{dc[0]:.0f} % / {dc[1]:.0f} % with 11 lights. {induced} induced gridlocks and "
         f"{viol} safety violations or drift in {n_runs:,} runs.",
         f"**%50'ye ulaşılan koşul: {n50} (toplam: {len(rows)})**; en iyisi %{best:.1f} "
         f"({TR_NAME[b['label']]} temel, {N_LIGHTS[b['lights']]} ışıklı yeşil dalga, talep {b['scale']:.1f}, "
         f"{ {'noyield': 'yol vermeyen', 'yield': 'yol veren'}[b['variant']] }). DQN'e karşı 11 ışıkla "
         f"%{dc[0]:.0f} / %{dc[1]:.0f}. Toplam koşu: {n_runs}; önceliğin yol açtığı kilitlenme "
         f"{induced}, "
         f"güvenlik ihlali veya kayma {viol}."),
        [SRC_302], rows, E_COLS, group="group"))  # fmt: skip
    doc.figure("F22_302_v1_six_vs_eleven", improvement_bars(
        rows, figdir / "F22_302_v1_six_vs_eleven.png"),
        ("Median EV transit improvement on osm_corridor_v1 per base controller and demand, green "
         "wave on the six pilots (plain) or on all 11 lights of the route (hatched). " + PH[0],
         "osm_corridor_v1'de temel kontrolcü ve talebe göre medyan AA geçiş iyileşmesi; yeşil "
         "dalga altı pilotta (düz) veya güzergâhtaki 11 ışığın tamamında (taralı). "
         + PH[1]))  # fmt: skip
    doc.table(Table(
        "E6_302_v1_extension", ("Extending the green wave from 6 to 11 lights (matched pairs)",
                                "Yeşil dalgayı 6'dan 11 ışığa genişletmek (eşleşmiş çiftler)"),
        ("Only pairs present in both settings and with an identical baseline run; p and 'seeds "
         "better' compare the EV transit with the green wave, 11 vs 6 lights, per scenario seed.",
         "Yalnız iki ayarda da bulunan ve önceliksiz koşusu birebir aynı olan çiftler; p ve "
         "'daha iyi tohum', yeşil dalgalı AA geçişini 11 ve 6 ışıkla senaryo tohumu bazında "
         "karşılaştırır."),
        (f"Eleven lights add {min(gains):.0f}–{max(gains):.0f} percentage points in every "
         "condition and on every seed: they roughly double the gain against fixed-time and "
         "multiply it several times against the learned controllers.",
         f"On bir ışık her koşulda ve her tohumda {min(gains):.0f}–{max(gains):.0f} yüzde puan "
         "ekliyor: kazancı sabit süreliye karşı yaklaşık iki katına, öğrenen kontrolcülere "
         "karşı birkaç katına çıkarıyor."),
        [SRC_302], ext,
        [Col("variant", "Variant", lambda r: VAR_TXT[r["variant"]]),
         Col("scale", "Demand", "{:.1f}"),
         Col("label", "Base controller", lambda r: name(r["label"])),
         Col("pairs", "Pairs"),
         Col("base_median_s", "EV median base (s)", "{:.0f}"),
         Col("six_pre_median_s", "EV median, 6 lights (s)", "{:.0f}"),
         Col("cor_pre_median_s", "EV median, 11 lights (s)", "{:.0f}"),
         Col("six_imp", "Improvement, 6 lights (%)", "{:.1f}"),
         Col("cor_imp", "Improvement, 11 lights (%)", "{:.1f}"),
         Col("gain_pp", "Gain (pp)", "{:+.1f}"),
         Col("p", "Wilcoxon p", lambda r: fmt_p(r["p"])),
         Col("wins", "Seeds better", lambda r: f"{r['wins']}/{r['n']}")],
        note=("Non-EV traffic also gains with 11 lights (Table E5: waiting −7 to −19 % instead "
              "of about 0 to +6 %). The five extra lights run an untuned equal-split plan, so "
              "the extra green for the main road helps; with tuned plans this side effect may "
              "shrink.",
              "11 ışıkla diğer araçlar da kazanıyor (Tablo E5: bekleme yaklaşık 0 ile +%6 yerine "
              "−%7 ile −%19). Ek beş ışık ayarlanmamış eşit bölünmüş bir planla çalışıyor; ana "
              "yola verilen ek yeşil yardımcı oluyor. Ayarlanmış planlarla bu yan etki "
              "küçülebilir.")))  # fmt: skip
    mrows = [r for r in miss if r["missing"]]
    yb = [r for r in ext if r["variant"] == "yield"]
    n_cmp, n_diff = sum(r["pairs"] + r["base_differs"] for r in yb), sum(
        r["base_differs"] for r in yb
    )
    n_yield = sum(r["expected"] for r in miss if r["variant"] == "yield")
    facts["302v1_sum"] |= {"n_yield": n_yield, "n_cmp": n_cmp, "n_diff": n_diff}
    doc.table(Table(
        "E7_302_v1_missing", ("Pairs lost to SUMO crashes (yield variant only)",
                              "SUMO çökmeleriyle kaybedilen çiftler (yalnız yol veren varyant)"),
        ("Expected = 10 seeds × policies; a lost pair is excluded from both of its runs.",
         "Beklenen = 10 tohum × politika; kaybedilen çift iki koşusuyla birlikte çıkarılır."),
        (f"{lost} of {sum(r['expected'] for r in miss)} pairs are missing, all in the yield "
         "variant; no condition lost more than 3 of 30 or 1 of 10.",
         f"Eksik çift: {lost} (toplam: {sum(r['expected'] for r in miss)}), hepsi yol veren varyantta; "
         "hiçbir koşul 30'da 3'ten ya da 10'da 1'den fazla kaybetmedi."),
        [SRC_302, "ai/runs/v1b_logs/"], mrows,
        [Col("variant", "Variant", lambda r: VAR_TXT[r["variant"]]),
         Col("lights", "Green-wave lights", lambda r: LIGHT_TXT[r["lights"]][0]),
         Col("scale", "Demand", "{:.1f}"), Col("label", "Base controller", lambda r: name(r["label"])),
         Col("expected", "Expected"), Col("present", "Present"), Col("missing", "Missing"),
         Col("lost", "Lost pairs (policy seed)")],
        note=("SUMO 1.28 segfaults inside its sublane lane-change model "
              "(MSLCM_SL2015 → MSLCHelper::getRoundaboutDistBonus) in the yield variant (sublane "
              "model + bluelight device). Every crash repeated at the same run on retry and when "
              "run alone; the same no-preemption runs crash in both light settings. The other "
              "controllers of a crashed job were rerun one per process. Separately, "
              f"{n_diff} of {n_cmp} yield baselines differ by 0.4–2.4 % between the two light settings although they "
              "should be identical, and did not reproduce when rerun; likely the same SUMO memory "
              "error (unproven). Table E6 drops them; conclusions do not change.",
              "SUMO 1.28 yol veren varyantta (alt şerit modeli + bluelight aygıtı) alt şerit "
              "şerit değiştirme modelinde çöküyor (MSLCM_SL2015 → "
              "MSLCHelper::getRoundaboutDistBonus). Her çökme yeniden denemede ve tek başına "
              "koşulduğunda aynı koşuda tekrarlandı; aynı önceliksiz koşular iki ışık ayarında da "
              "çöküyor. Çöken işteki diğer kontrolcüler süreç başına bir tane olacak şekilde "
              "yeniden koşuldu. Ayrıca yol veren varyantta karşılaştırılan önceliksiz koşulardan "
              f"bazıları (sayı: {n_diff}, toplam: {n_cmp}) aynı olması gerekirken iki ışık "
              "ayarı arasında %0.4–2.4 farklı ve yeniden koşulduğunda tekrarlanmadı; muhtemelen aynı SUMO bellek hatası (kanıtlanmadı). Tablo E6 "
              "bunları dışarıda bırakıyor; sonuçlar değişmiyor.")))  # fmt: skip


def update_scorecard(S: list[dict], facts: dict) -> None:
    """Add the v1 302 and morning-peak results to the scorecard rows."""
    s = facts["302v1_sum"]
    rows = {r["Criterion"]: r for r in S}

    def row(prefix: str) -> dict:
        return next(r for k, r in rows.items() if k.startswith(prefix))

    r = row("EV transit ≥ 50 %")
    r["Measured result"] = (
        f"OSM v1, 11-light green wave: vs fixed-time {s['fc'][0]:.0f} % / {s['fc'][1]:.0f} % "
        f"(demand 1.0 / 1.5), vs DQN {s['dc'][0]:.0f} % / {s['dc'][1]:.0f} %; 6 lights vs "
        f"fixed-time {s['fs'][0]:.0f} % / {s['fs'][1]:.0f} %. Earlier: " + r["Measured result"]
    )
    r["Condition"] += "; v1: 10 seeds, yield and no-yield"
    r["Explanation"] = ("Not reached on v1 in any of 32 conditions; met only on toy at peak "
                        "against fixed-time.")  # fmt: skip
    r = row("KPI EV transit")
    r["Measured result"] = (f"best valid on OSM v1: {s['best']:.1f} %; "
                            + r["Measured result"])  # fmt: skip
    r = row("Safe, smooth hand-back")
    rec = [x["recovered_share_pct"] for x in facts["302v1"]]
    r["Measured result"] = (
        f"OSM v1: {s['viol']} violations, {s['induced']} induced gridlocks in {s['runs']:,} runs; "
        f"recovered ≤ 180 s: {min(rec):.0f}–{max(rec):.0f} %. Earlier: " + r["Measured result"]
    )
    r["Explanation"] = ("Safe everywhere and no induced gridlock on v1; recovery within 180 s is "
                        "not reached for every release, least at demand 1.5.")  # fmt: skip
    ip = row("Open item: IPPO")
    pr = facts["probe"]
    stress = [x for x in pr if x["Training"].startswith("am_peak_stress")]
    g = {(x["fixture"], x["controller"], x["vs"]): x for x in facts["peak_sig"]}
    i2 = g[(PEAK_FX["am_peak_stress"], "ippo_mean", "Fixed-time")]
    ip["Measured result"] = (
        f"stress peak: training stalled in {max(x['kl'] for x in stress):.0f} % of episodes; "
        f"evaluation travel {i2['dt']:+.1f} % vs fixed-time. " + ip["Measured result"]
    )
    ip["Explanation"] = ("The training stall did not return under heavy jams on v1; IPPO is "
                         "still slightly worse than fixed-time in the saturated peaks, and DQN "
                         "stays the main learned controller.")  # fmt: skip


def inconsistency_rows(facts: dict) -> list[dict]:
    P = facts["peaks"]
    st = P[(P.fixture == PEAK_FX["am_peak_stress"]) & P.controller.isin(["fixed_time", "webster"])]
    return [{
        "Where": "ai/configs/fixtures.yaml (osm_corridor_v1_am_peak_stress), before v0.3",
        "Stated": "under fixed-time and Webster control this network gridlocks",
        "Raw data": (f"v1b_final: teleports {st.teleports.mean():.1f} per run, 0 gridlocks; "
                     f"{st.not_inserted.mean():,.0f} vehicles not inserted at the end"),
        "Resolution": "it saturates at the entries, it does not gridlock; description corrected",
    }]  # fmt: skip


def limits(facts: dict) -> list[tuple[str, str]]:
    s = facts["302v1_sum"]
    return [
        (
            "**SUMO crashes in the yield variant.** SUMO 1.28 segfaults deterministically in its "
            f"sublane model in {s['lost']} of {s['n_yield']} yield pairs on v1 (Table E7) and 2 of "
            f"50 on v0; {s['n_diff']} more yield baselines were not reproducible. The yield results "
            "rest on the remaining matched pairs. A newer SUMO release may fix this; to be checked "
            "before the real network.",
            "**Yol veren varyantta SUMO çökmeleri.** SUMO 1.28 alt şerit modelinde belirlenimci "
            f"olarak çöküyor: v1'de yol veren çiftlerden {s['lost']} tanesi (toplam: "
            f"{s['n_yield']}, Tablo E7), v0'da 50 çiftten 2 tanesi. Ayrıca {s['n_diff']} önceliksiz "
            "koşu yeniden üretilemedi. Yol veren sonuçlar kalan eşleşmiş çiftlere dayanıyor. Daha "
            "yeni bir SUMO sürümü bunu düzeltebilir; gerçek ağdan önce kontrol edilmeli.",
        ),
        (
            "**Morning peaks.** The calibrated peaks are limited by the boundary entries (1,700–2,350 "
            "vehicles never enter in 1 h), so they hardly separate the controllers. The policies "
            "were not trained on them.",
            "**Sabah zirveleri.** Kalibre zirveler ağın sınır girişleriyle sınırlı (1 sa içinde "
            "1.700–2.350 araç hiç giremiyor); bu yüzden kontrolcüleri pek ayırmıyorlar. Politikalar "
            "bu talepte eğitilmedi.",
        ),
    ]
