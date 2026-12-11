"""Report sections on osm_corridor_v1, the rebuilt OSM network (new in results v0.2)."""

# ruff: noqa: E501  (bilingual report prose and header tables; splitting hurts reading)

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from corridor_ai.common.paths import RUNS_DIR
from corridor_ai.reporting import figures as F
from corridor_ai.reporting.data import compare, episodes, eval_results, name, tb_scalars
from corridor_ai.reporting.doc import Col, Doc, Table, fmt_p
from corridor_ai.reporting.tables import PH, SIG_COLS, metric_cols, metric_rows, sig_rows

FIXTURE_V1 = "osm_corridor_v1"
EVAL_V1 = "ai/runs/eval/osm_corridor_v1/v1six_final/results.csv"
MAIN_V1 = ["fixed_time", "webster", "ippo_mean", "dqn_mean"]
W, T = "mean_waiting_time_s", "mean_travel_time_s"
BINS = [(0.0, 1.0, "< 1.0"), (1.0, 1.15, "1.0–1.15"), (1.15, 9.0, "> 1.15")]


def load_v1() -> pd.DataFrame:
    """The v1 evaluation. DQN seeds are renamed: ``dqn_s0`` alone means the single v0 DQN."""
    df = eval_results(RUNS_DIR / "eval" / FIXTURE_V1 / "v1six_final")
    df["controller"] = df.controller.replace({f"dqn_s{i}": f"dqn3_s{i}" for i in range(3)})
    return df


def stall_rows(runs: dict[str, pd.DataFrame]) -> list[dict]:
    """Per network and training-demand bin: how often PPO stopped updating, and gridlock signs."""
    rows = []
    for label, ep in runs.items():
        for lo, hi, text in BINS:
            s = ep[(ep.scale >= lo) & (ep.scale < hi)]
            rows.append({"Network": label, "Demand bin": text, "Episodes": len(s),
                         "kl": 100 * float((s.approx_kl < 1e-4).mean()),
                         "vl": float(s.value_loss.median()),
                         "tp": float(s.sim_teleports.mean())})  # fmt: skip
    return rows


def ippo_rows(v0: pd.DataFrame, v1: pd.DataFrame) -> list[dict]:
    """IPPO against fixed-time over 1 h, old and new network side by side."""
    rows = []
    for label, df, ctrl in (("osm_corridor (v0)", v0, "ippo1h_mean"),
                            ("osm_corridor_v1", v1, "ippo_mean")):  # fmt: skip
        for sc in sorted(set(df.scale)):
            s = df[np.isclose(df.scale, sc)]
            ft, ip = s[s.controller == "fixed_time"], s[s.controller == ctrl]
            c = compare(s, ctrl, "fixed_time", W)
            rows.append({"Network": label, "scale": sc, "ft": ft[W].mean(), "ippo": ip[W].mean(),
                         "dw": c["delta_pct"], "pw": c["p"], "ww": c["wins"], "n": c["n"],
                         "tp_ft": ft.teleports.mean(), "tp": ip.teleports.mean()})  # fmt: skip
    return rows


def sec_v1(doc: Doc, R: Any, facts: dict, figdir: Path) -> None:
    d = R.v1
    doc.h(3, "4.1 Main result: osm_corridor_v1 (new in v0.2)",
          "4.1 Ana sonuç: osm_corridor_v1 (v0.2'de yeni)")  # fmt: skip
    doc.p(
        "osm_corridor_v1 is the rebuilt network of the same area: 24 lights, squares joined into "
        "one junction each, no teleports under fixed-time control at demand 1.0. Demand rates are "
        "those of the old osm_corridor. IPPO (3 seeds × 300 episodes of 1 h) and DQN (3 seeds × "
        "150 episodes of 30 min) were trained from scratch with the same settings as before. "
        "Evaluation: 10 held-out seeds, 1 h after warm-up. **The emergency corridor (302) and the "
        "forecast (303) were not rerun on v1**; sections 5 and 6 are unchanged from v0.1.",
        "osm_corridor_v1 aynı bölgenin yeniden kurulan ağıdır: 24 ışık, meydanlar tek kavşak "
        "olarak birleştirildi, talep 1.0'da sabit süreli kontrolde ışınlanma yok. Talep oranları "
        "eski osm_corridor ile aynı. IPPO (3 tohum × 1 sa'lik 300 bölüm) ve DQN (3 tohum × 30 "
        "dk'lık 150 bölüm) öncekiyle aynı ayarlarla sıfırdan eğitildi. Değerlendirme: görülmemiş "
        "10 tohum, ısınmadan sonra 1 sa. **Acil koridor (302) ve tahmin (303) v1'de yeniden "
        "koşulmadı**; 5. ve 6. bölümler v0.1 ile aynıdır.")  # fmt: skip
    rows = metric_rows(d, MAIN_V1)
    w = {(r["scale"], r["controller"]): r[W] for r in rows}
    facts["v1_rows"] = rows
    doc.table(Table(
        "V1_metrics", ("v1: all traffic metrics per controller and demand (10 seeds, 1 h)",
                       "v1: kontrolcü ve talebe göre tüm trafik metrikleri (10 tohum, 1 sa)"),
        ("IPPO and DQN are the per-seed mean of 3 policies; mean ± 95 % CI over 10 seeds; bold = "
         "best value within each demand level.",
         "IPPO ve DQN, 3 politikanın tohum bazında ortalaması; 10 tohumda ortalama ± %95 GA; "
         "kalın = her talep düzeyindeki en iyi değer."),
        (f"DQN waits least at every demand, IPPO is close behind. At demand 1.0: fixed-time "
         f"{w[(1.0, 'fixed_time')]:.1f} s, Webster {w[(1.0, 'webster')]:.1f} s, IPPO "
         f"{w[(1.0, 'ippo_mean')]:.1f} s, DQN {w[(1.0, 'dqn_mean')]:.1f} s. At peak, Webster is "
         f"worse than fixed-time.",
         f"DQN her talepte en az bekletiyor, IPPO hemen arkasında. Talep 1.0'da: sabit süreli "
         f"{w[(1.0, 'fixed_time')]:.1f} sn, Webster {w[(1.0, 'webster')]:.1f} sn, IPPO "
         f"{w[(1.0, 'ippo_mean')]:.1f} sn, DQN {w[(1.0, 'dqn_mean')]:.1f} sn. Zirvede Webster "
         f"sabit süreliden kötü."),
        [EVAL_V1], rows, metric_cols(False), group="group"))  # fmt: skip
    srows = sig_rows(d, MAIN_V1[1:], ["fixed_time", "webster"])
    facts["v1_sig"] = srows
    learned = [r for r in srows if r["controller"] != "webster"]
    all_won = all(r["ww"] == r["n"] and r["wt"] == r["n"] for r in learned)
    doc.table(Table(
        "V2_significance", ("v1: every controller vs fixed-time and vs Webster (paired over 10 "
                            "seeds)",
                            "v1: her kontrolcü, sabit süreli ve Webster'a karşı (10 tohumda "
                            "eşleştirilmiş)"),
        ("Δ = change of the mean (negative = better); * = Wilcoxon p < 0.05; 0.0020 is the "
         "smallest p possible with 10 seeds.",
         "Δ = ortalamadaki değişim (negatif = daha iyi); * = Wilcoxon p < 0.05; 0.0020, 10 "
         "tohumla ulaşılabilecek en küçük p değeridir."),
        (("IPPO and DQN beat both baselines on every seed, at every demand, in waiting and in "
          "travel time.", "IPPO ve DQN her tohumda, her talepte, hem beklemede hem yolculuk "
          "süresinde iki temel yöntemi de geçiyor.") if all_won else
         ("The learned controllers do not win every seed; see the 'seeds won' columns.",
          "Öğrenen kontrolcüler her tohumu kazanmıyor; 'kazanılan tohum' sütunlarına bakın.")),
        [EVAL_V1], srows, SIG_COLS[1:],
        note=("v1's fixed-time plan is a synthesized equal split, not the municipality's timing, "
              "and Webster uses an assumed, unswept saturation flow (1800 veh/h/lane). Both may "
              "make the learned controllers look better than they would against tuned plans.",
              "v1'in sabit süreli planı belediyenin planı değil, eşit bölünmüş sentetik bir "
              "plandır; Webster ise v1'de taranmamış, varsayılan bir doygunluk akımı kullanır "
              "(1800 araç/sa/şerit). İkisi de öğrenen kontrolcüleri, ayarlanmış planlara göre "
              "olacağından daha iyi gösterebilir.")))  # fmt: skip
    doc.figure("F15_v1_waiting", F.waiting_bars(
        d, MAIN_V1, figdir / "F15_v1_waiting.png",
        "Mean waiting time on osm_corridor_v1 (10 held-out seeds, 1 h)"),
        ("Mean waiting time per vehicle ± 95 % CI on osm_corridor_v1 at three demand levels. "
         + PH[0],
         "osm_corridor_v1'de üç talep düzeyinde araç başına ortalama bekleme ± %95 GA. "
         + PH[1]))  # fmt: skip
    _learning(doc, R, facts, figdir)
    _ippo(doc, R, facts, figdir)


def _learning(doc: Doc, R: Any, facts: dict, figdir: Path) -> None:
    rows, curves = [], {"IPPO (1-h episodes)": [], "DQN (30-min episodes)": []}
    for r in R.v1_train:
        tb, ep = tb_scalars(r["dir"]), episodes(r["dir"])
        curves[next(k for k in curves if k.startswith(r["algo"]))].append(tb)
        w = tb["eval/mean_waiting_time_s"].dropna()
        rows.append({"Run": r["run"], "Algorithm": r["algo"], "Episodes": len(ep),
                     "Horizon (s)": 3600 if r["algo"] == "IPPO" else 1800,
                     "w0": w.iloc[0], "w5": w.iloc[-5:].mean(), "w5min": w.iloc[-5:].min(),
                     "w5max": w.iloc[-5:].max(),
                     "Training wall time (min)": ep.wall_s.sum() / 60})  # fmt: skip
    rows.sort(key=lambda r: (r["Algorithm"] == "DQN", r["Run"]))
    facts["v1_learning"] = rows
    better = sum(r["w5"] < r["w0"] for r in rows)
    doc.table(Table(
        "V5_learning", ("v1: deterministic evaluation on fixed seed 999 during training",
                        "v1: eğitim sırasında sabit tohum 999'da deterministik değerlendirme"),
        ("'First eval' = first evaluation during training; 'last 5' = mean (min–max). IPPO is "
         "evaluated on 1-h and DQN on 30-min episodes, so compare only within one algorithm.",
         "'İlk değ.' = eğitimdeki ilk değerlendirme; 'son 5' = ortalama (min–maks). IPPO 1 sa, "
         "DQN 30 dk bölümlerde değerlendirilir; yalnız aynı algoritma içinde karşılaştırın."),
        (f"{better} of {len(rows)} runs end with less waiting than at their first evaluation.",
         f"İlk değerlendirmesinden daha az beklemeyle biten koşu: {better}/{len(rows)}."),
        ["ai/runs/{ppo_ippo,dqn}/osm_corridor_v1/v1six_*"], rows,
        [Col("Run", "Run"), Col("Algorithm", "Algorithm"), Col("Episodes", "Episodes"),
         Col("Horizon (s)", "Horizon (s)"), Col("w0", "First eval waiting (s)", "{:.1f}"),
         Col("w5", "Last 5 evals waiting (s)",
             lambda r: f"{r['w5']:.1f} ({r['w5min']:.1f}–{r['w5max']:.1f})"),
         Col("Training wall time (min)", "Training wall time (min)", "{:.0f}")]))  # fmt: skip
    doc.figure("F16_v1_learning", F.learning_curves(
        curves, figdir / "F16_v1_learning.png", "Learning curves on osm_corridor_v1",
        {"IPPO (1-h episodes)": F.COLORS["ippo_mean"],
         "DQN (30-min episodes)": F.COLORS["dqn_mean"]}),
        ("Return and mean waiting on the fixed evaluation seed during training on "
         "osm_corridor_v1, 3 seeds each; absolute values differ because IPPO is evaluated on "
         "1-h and DQN on 30-min episodes. " + PH[0],
         "osm_corridor_v1 eğitimi sırasında sabit değerlendirme tohumunda ödül ve ortalama "
         "bekleme, her biri 3 tohum; IPPO 1 sa, DQN 30 dk bölümlerde değerlendirildiği için "
         "mutlak değerler farklıdır. " + PH[1]))  # fmt: skip


def _ippo(doc: Doc, R: Any, facts: dict, figdir: Path) -> None:
    old = pd.concat([episodes(r["dir"]) for r in R.train_runs
                     if r["family"] == "ippo1h" and r["fixture"] == "osm_corridor"],
                    ignore_index=True)  # fmt: skip
    new = pd.concat([episodes(r["dir"]) for r in R.v1_train if r["algo"] == "IPPO"],
                    ignore_index=True)  # fmt: skip
    series = {"osm_corridor (v0)": old, "osm_corridor_v1": new}
    krows = stall_rows(series)
    hi = {r["Network"]: r for r in krows if r["Demand bin"] == "> 1.15"}
    o, n = hi["osm_corridor (v0)"], hi["osm_corridor_v1"]
    vrows = ippo_rows(R.ippo1h[R.ippo1h.fixture == "osm_corridor"], R.v1)
    facts["v1_ippo"], facts["v1_stall"] = vrows, krows
    doc.p(
        "**Is IPPO's problem gone?** On the old osm_corridor, IPPO was worse than fixed-time over "
        "1 h and stopped learning at high demand (section 4.5). Both trainings used the same "
        "settings, so the network is the only difference. On v1 neither symptom appears. The "
        "likely reason is that v1 does not jam: once a network is gridlocked, every action gives "
        "a bad reward and the policy cannot learn from it. **The algorithm itself was not "
        "improved**, so the weakness may return on a network that jams. The saturated morning "
        "peak of v1 (osm_corridor_v1_am_peak) has not been evaluated with IPPO or DQN.",
        "**IPPO'nun sorunu geçti mi?** Eski osm_corridor'da IPPO 1 saatte sabit süreliden kötüydü "
        "ve yüksek talepte öğrenmeyi bırakıyordu (bölüm 4.5). İki eğitim de aynı ayarları "
        "kullandı; tek fark ağdır. v1'de iki belirti de görülmüyor. Olası neden v1'in "
        "kilitlenmemesi: ağ kilitlenince her aksiyon kötü ödül verir ve politika bundan bir şey "
        "öğrenemez. **Algoritmanın kendisi iyileştirilmedi**; kilitlenen bir ağda zayıflık geri "
        "gelebilir. v1'in doygun sabah zirvesi (osm_corridor_v1_am_peak) IPPO veya DQN ile "
        "henüz değerlendirilmedi.")  # fmt: skip
    doc.table(Table(
        "V3_ippo_v0_vs_v1", ("IPPO (trained on 1-h episodes) vs fixed-time over 1 h: old and new "
                             "network",
                             "1 sa bölümlerle eğitilmiş IPPO ile sabit süreli, 1 sa: eski ve yeni "
                             "ağ"),
        ("Mean of 3 IPPO policies over 10 seeds; compare Δ, not the absolute seconds, between "
         "the two networks.",
         "10 tohumda 3 IPPO politikasının ortalaması; iki ağ arasında mutlak saniyeleri değil "
         "Δ'yı karşılaştırın."),
        ("On the old network IPPO is worse than fixed-time at demand 1.0 (not significant) and 1.5; "
         "on v1 it beats fixed-time on every seed.",
         "IPPO eski ağda 1.0 (anlamlı değil) ve 1.5 talepte sabit süreliden kötü; v1'de her "
         "tohumda sabit süreliyi geçiyor."),
        ["ai/runs/eval/osm_corridor/ippo1h_final/results.csv", EVAL_V1], vrows,
        [Col("Network", "Network"), Col("scale", "Demand", "{:.1f}"),
         Col("ft", "Fixed-time waiting (s)", "{:.1f}"), Col("ippo", "IPPO waiting (s)", "{:.1f}"),
         Col("dw", "Δ waiting (%)", lambda r: f"{r['dw']:+.1f}" + ("*" if r["pw"] < 0.05 else "")),
         Col("pw", "p (waiting)", lambda r: fmt_p(r["pw"])),
         Col("ww", "Seeds won (waiting)", lambda r: f"{r['ww']}/{r['n']}"),
         Col("tp_ft", "Teleports, fixed-time", "{:.1f}"),
         Col("tp", "Teleports, IPPO", "{:.1f}")]))  # fmt: skip
    doc.table(Table(
        "V4_ippo_stall", ("Does IPPO still stop learning at high demand? Training episodes per "
                          "demand bin",
                          "IPPO yüksek talepte hâlâ öğrenmeyi bırakıyor mu? Talep aralığına göre "
                          "eğitim bölümleri"),
        ("'Share KL < 1e-4' = episodes in which the policy practically did not change; teleports "
         "= vehicles removed after being stuck.",
         "'KL < 1e-4 payı' = politikanın pratikte değişmediği bölümler; ışınlanma = sıkışıp "
         "kaldırılan araçlar."),
        (f"Above demand 1.15 the policy stopped updating in {o['kl']:.0f} % of the episodes on "
         f"the old network and in {n['kl']:.0f} % on v1; teleports per episode fall from "
         f"{o['tp']:.0f} to {n['tp']:.1f}.",
         f"1.15 talebin üstünde politikanın güncellenmediği bölümlerin payı: eski ağda "
         f"%{o['kl']:.0f}, v1'de %{n['kl']:.0f}. Bölüm başına ışınlanma: eski ağda {o['tp']:.0f}, "
         f"v1'de {n['tp']:.1f}."),
        ["ai/runs/ppo_ippo/{osm_corridor/ippo1h,osm_corridor_v1/v1six_ppo}_seed*/episodes.csv"],
        krows,
        [Col("Network", "Network"), Col("Demand bin", "Demand bin"), Col("Episodes", "Episodes"),
         Col("kl", "Share KL < 1e-4 (%)", "{:.0f}"), Col("vl", "Median value loss", "{:.2f}"),
         Col("tp", "Mean teleports", "{:.1f}")]))  # fmt: skip
    doc.figure("F17_ippo_v0_vs_v1", F.kl_vs_scale(
        series, figdir / "F17_ippo_v0_vs_v1.png",
        "IPPO training on the old and the new OSM network"),
        ("Each dot is one IPPO training episode (1-h episodes, 3 seeds pooled): PPO update size "
         "(left, log scale) and teleports (right) against the demand of the episode. " + PH[0],
         "Her nokta bir IPPO eğitim bölümüdür (1 sa, 3 tohum birlikte): PPO güncelleme "
         "büyüklüğü (sol, log ölçek) ve ışınlanma (sağ), bölümün talebine karşı. "
         + PH[1]))  # fmt: skip


def add_v1_appendix(doc: Doc, R: Any) -> None:
    ctrls = ["fixed_time", "webster", "ippo_s0", "ippo_s1", "ippo_s2", "ippo_mean",
             "dqn3_s0", "dqn3_s1", "dqn3_s2", "dqn_mean"]  # fmt: skip
    rows = []
    for (sc, seed), g in R.v1.groupby(["scale", "seed"]):
        g = g.set_index("controller")
        rows.append({"scale": sc, "Seed": seed, "group": f"{sc}{seed}"}
                    | {c: float(g.loc[c, W]) for c in ctrls})  # fmt: skip
    doc.table(Table(
        "P5_v1_per_seed", ("v1 mean waiting (s/veh) per seed, every policy",
                           "v1 tohum bazında ortalama bekleme (sn/araç), her politika"),
        ("One row per demand and seed; bold = lowest waiting in that row.",
         "Her satır bir talep ve tohum; kalın = o satırdaki en düşük bekleme."),
        ("All three training seeds of IPPO and DQN behave alike.",
         "IPPO ve DQN'in üç eğitim tohumu da benzer davranıyor."),
        [EVAL_V1], rows,
        [Col("scale", "Demand", "{:.1f}"), Col("Seed", "Seed")]
        + [Col(c, name(c), "{:.1f}", "min") for c in ctrls], group="group"))  # fmt: skip


def v1_scorecard(scores: list[dict], R: Any, facts: dict) -> None:
    """Add the v1 results to the signal-control rows of the scorecard."""
    row = {next(k for k in ("MARL state", "Loss and", "KPI intersection", "KPI peak", "KPI CO₂",
                            "Open item: IPPO", "other")
                if r["Criterion"].startswith(k) or k == "other"): r for r in scores}  # fmt: skip

    def d(scale: float, metric: str, base: str = "fixed_time") -> dict:
        return compare(R.v1[np.isclose(R.v1.scale, scale)], "dqn_mean", base, metric)

    for key in ("KPI intersection", "KPI peak", "KPI CO₂"):
        row[key]["Condition"] += "; v1: 1 h"
    w, ww = d(1.0, W), d(1.0, W, "webster")
    row["KPI intersection"]["Measured result"] = (
        f"DQN on OSM v1 {w['delta_pct']:+.0f} % (p = {fmt_p(w['p'])}), vs Webster "
        f"{ww['delta_pct']:+.0f} %. Earlier: " + row["KPI intersection"]["Measured result"])  # fmt: skip
    row["KPI intersection"]["Explanation"] = (
        "The number is reached on v1 and toy, but both fixed-time plans are untuned; the real "
        "plans are needed to confirm it.")  # fmt: skip
    row["KPI peak"]["Measured result"] = (f"DQN on OSM v1 {d(1.5, T)['delta_pct']:+.0f} %. Earlier: "
                                          + row["KPI peak"]["Measured result"])  # fmt: skip
    row["KPI peak"]["Explanation"] = "Met on toy; a clear but smaller gain on v1."
    row["KPI CO₂"]["Measured result"] = (
        f"DQN on OSM v1 {d(1.0, 'co2_g_per_km')['delta_pct']:+.1f} %. Earlier: "
        + row["KPI CO₂"]["Measured result"])  # fmt: skip
    row["KPI CO₂"]["Explanation"] = "Large cut on toy, a small one on v1."
    v = next(r for r in facts["v1_ippo"] if r["Network"] == FIXTURE_V1 and r["scale"] == 1.0)
    won = all(r["ww"] == r["n"] for r in facts["v1_ippo"] if r["Network"] == FIXTURE_V1)
    ip = row["Open item: IPPO"]
    ip["Measured result"] = (f"OSM v1, 1.0: IPPO {v['ippo']:.0f} s vs fixed-time {v['ft']:.0f} s "
                             f"({v['dw']:+.0f} %, {v['ww']}/{v['n']} seeds). Earlier: "
                             + ip["Measured result"])  # fmt: skip
    ip["Status"] = "🟡 partially met" if won else "❌ not met"
    ip["Explanation"] = ("Holds up on v1, failed on the old network. Same algorithm, so it may "
                         "fail again on a network that jams.")  # fmt: skip
