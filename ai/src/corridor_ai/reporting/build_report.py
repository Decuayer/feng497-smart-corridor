"""Build the results report for TASK-301/302/303 from the measured run outputs.

    python -m corridor_ai.reporting.build_report [--skip-tests] [--skip-history]

Reads only ai/runs/ (and git history for the test counts); starts no training or evaluation.
Writes ai/reports/results_v0.3/{REPORT.md, figures/*.png, tables/*.csv} and the Turkish
version to _local/reports/REPORT_v0.3_tr.md (gitignored). results_v0.1 and v0.2 are kept as published. Every number is a relative result on a
placeholder fixture, not the real digital twin.
"""

# ruff: noqa: E501  (bilingual report prose and header tables; splitting hurts reading)

from __future__ import annotations

import argparse
import json
import tempfile
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from corridor_ai.common.paths import AI_DIR, REPO_ROOT, RUNS_DIR
from corridor_ai.reporting import figures as F
from corridor_ai.reporting import tests_history, v1b
from corridor_ai.reporting.data import (
    FIX_SHORT,
    FIXTURES,
    ci95,
    compare,
    corridor_row,
    episodes,
    eval_results,
    first_float,
    forecast_metrics,
    llm_metrics,
    load_corridor,
    name,
    order_key,
    read_csv,
    rel,
    tb_scalars,
)
from corridor_ai.reporting.doc import Col, Doc, Table, fmt_p
from corridor_ai.reporting.tables import PH, SIG_COLS, metric_cols, metric_rows, sig_rows
from corridor_ai.reporting.v1 import FIXTURE_V1, add_v1_appendix, load_v1, sec_v1, v1_scorecard

OUT_DIR = AI_DIR / "reports" / "results_v0.3"
TR_PATH = REPO_ROOT / "_local" / "reports" / "REPORT_v0.3_tr.md"
EVAL = RUNS_DIR / "eval"
MAIN = ["fixed_time", "webster", "ippo_mean", "dqn_s0"]


def yn(b: bool) -> str:
    return "yes" if b else "no"


def pm(v: float, e: float, f: str = "{:.1f}") -> str:
    return f.format(v) + ("" if e != e else " ± " + f.format(e))


def sig(p: float) -> str:
    return "significant" if p == p and p < 0.05 else "not significant"


def sig_tr(p: float) -> str:
    return "anlamlı" if p == p and p < 0.05 else "anlamlı değil"


# ============================================================== data loading
class Runs:
    def __init__(self) -> None:
        self.b301a = eval_results(EVAL / "toy_corridor/301a_smoke")
        self.b301b = pd.concat([eval_results(EVAL / f"{fx}/301b_final") for fx in FIXTURES],
                               ignore_index=True)  # fmt: skip
        self.h3600 = eval_results(EVAL / "osm_corridor/301b_horizon3600")
        self.ippo1h = pd.concat(
            [eval_results(EVAL / f"{fx}/ippo1h_final") for fx in FIXTURES
             if (EVAL / f"{fx}/ippo1h_final").exists()], ignore_index=True)  # fmt: skip
        self.sweep = read_csv(EVAL / "webster_sensitivity/results.csv")
        self.fc = forecast_metrics()
        self.alerts = json.loads((RUNS_DIR / "forecasting/toy_28d/alerts/alerts.json")
                                 .read_text("utf-8"))  # fmt: skip
        runs = self._train_runs()
        self.train_runs = [r for r in runs if r["fixture"] in FIXTURES]
        self.v1_train = [r for r in runs if r["fixture"] == FIXTURE_V1]
        self.v1 = load_v1()

    @staticmethod
    def _train_runs() -> list[dict]:
        out = []
        for algo, base in (("IPPO", RUNS_DIR / "ppo_ippo"), ("DQN", RUNS_DIR / "dqn")):
            for d in sorted(base.glob("*/*/episodes.csv")):
                run = d.parent
                fam = run.name.rsplit("_seed", 1)[0]
                out.append({"algo": algo, "fixture": run.parent.name, "run": run.name,
                            "family": fam, "dir": run})  # fmt: skip
        return out


FAMILY_NAMES = {
    "301a_smoke": ("301a smoke (20 ep)", "301a deneme (20 bölüm)"),
    "302_osm_smoke": ("302 OSM smoke (40 ep)", "302 OSM deneme (40 bölüm)"),
    "301b_ippo": ("301b IPPO, 30-min episodes", "301b IPPO, 30 dk bölüm"),
    "301b_dqn": ("301b DQN, 30-min episodes", "301b DQN, 30 dk bölüm"),
    "ippo1h": ("IPPO, 1-h episodes", "IPPO, 1 sa bölüm"),
}


# ================================================================== sections
def sec_setup(doc: Doc, R: Runs) -> None:
    doc.h(2, "2. Experimental setup", "2. Deney düzeni")
    doc.p(
        "All experiments run in SUMO 1.28 with the `corridor_ai` package. Nothing was tested on "
        "live municipal controllers. **All three networks are placeholders**: the team's real "
        "digital twin (network, calibrated demand) is not delivered yet, so every number below "
        "is a *relative* comparison between controllers on the same placeholder network.",
        "Tüm deneyler SUMO 1.28 ve `corridor_ai` paketiyle yapıldı; gerçek belediye "
        "kontrolcülerinde hiçbir test yapılmadı. **Üç ağ da yer tutucudur (placeholder)**: "
        "ekibin gerçek dijital ikizi (ağ ve kalibre edilmiş talep) henüz teslim edilmedi. Bu "
        "yüzden aşağıdaki her sayı, aynı yer tutucu ağ üzerinde kontrolcüler arasındaki *göreli* "
        "bir karşılaştırmadır.")  # fmt: skip
    doc.table(Table(
        "T01_fixtures", ("Simulation networks (fixtures) used in this report",
                         "Bu raporda kullanılan simülasyon ağları (fikstürler)"),
        ("One row per network; 'why placeholder' says what is missing for real-world claims.",
         "Her satır bir ağ; 'neden yer tutucu' sütunu gerçek dünya iddiası için eksik olanı söyler."),
        ("The toy corridor is a clean 6-junction test bed; the OSM corridor uses the real street "
         "layout of the pilot area but invented demand.",
         "Oyuncak koridor 6 kavşaklı temiz bir test ortamıdır; OSM koridoru pilot bölgenin gerçek "
         "sokak yapısını kullanır ancak talep uydurmadır."),
        ["ai/configs/fixtures.yaml", "ai/sim_fixtures/"],
        [{"Fixture": "toy_corridor", "Network": "6 signalised junctions in a line, 3.0 km, "
          "netconvert 2-phase plans (fixed-time = untuned 42 s / 42 s split)",
          "Demand": "synthetic corridor + cross flows",
          "Why placeholder": "not a real network; fixed-time plan is untuned, so Webster is the "
          "fair reference"},
         {"Fixture": "osm_corridor", "Network": "OSM extract of the Alsancak–Konak pilot area, "
          "29 lights, 6 agents (3 TLS ids are DRAFT candidates), corridor 2.04 km / 3.18 km",
          "Demand": "PLACEHOLDER corridor-focused random trips (not calibrated to IZUM)",
          "Why placeholder": "TLS ids unconfirmed by the simulation owner; demand uncalibrated; "
          "4 non-agent lights on the EV route"},
         {"Fixture": "osm_corridor_v1", "Network": "rebuilt OSM network of the same area (new in "
          "v0.2): 24 lights, 6 agents, squares joined into one junction each, corridor 3.54 km "
          "(Konak → Alsancak)",
          "Demand": "same placeholder rates as osm_corridor (not calibrated to IZUM)",
          "Why placeholder": "signal plans synthesized (equal split, 90 s), not the "
          "municipality's; pilot mapping is DRAFT; demand uncalibrated"}],
        [Col("Fixture", "Fixture"), Col("Network", "Network"), Col("Demand", "Demand"),
         Col("Why placeholder", "Why placeholder")]))  # fmt: skip
    doc.table(Table(
        "T02_controllers", ("Controllers compared, in plain language",
                            "Karşılaştırılan kontrolcüler (sade anlatım)"),
        ("Same order in every table and figure: Fixed-time, Webster, IPPO, DQN.",
         "Her tabloda ve şekilde aynı sıra: Sabit süreli, Webster, IPPO, DQN."),
        ("Two classical baselines and two learned (reinforcement-learning) controllers. All of "
         "them go through the same safety layer.",
         "İki klasik temel yöntem ve iki öğrenen (pekiştirmeli öğrenme) kontrolcü; hepsi aynı "
         "güvenlik katmanından geçer."),
        ["ai/docs/signal_control.md", "ai/docs/mdp_formulation.md"],
        [{"Controller": "Fixed-time", "Plain description": "Every light repeats the same "
          "timetable regardless of traffic (today's typical system). Greens clamped to 10–60 s."},
         {"Controller": "Webster", "Plain description": "Classical traffic-engineering formula: "
          "green times proportional to measured flows; assumes a saturation flow of 1800 "
          "veh/h/lane (ASSUMPTION, swept 1500–1900)."},
         {"Controller": "IPPO", "Plain description": "Learned policy (PPO, one shared network for "
          "the 6 intersections). Trained 3 times with different random seeds; 'mean of 3' "
          "averages them."},
         {"Controller": "DQN", "Plain description": "Learned policy (Double DQN, shared network). "
          "Trained once (seed 0) on toy and osm_corridor, 3 times on osm_corridor_v1."},
         {"Controller": "SUMO actuated (reference)", "Plain description": "SUMO's built-in "
          "programs; shown once as a reference only, because they do not respect the safety "
          "limits."}],
        [Col("Controller", "Controller"), Col("Plain description", "Description")]))  # fmt: skip
    doc.table(
        Table(
            "T03_metrics",
            ("Metrics and their meaning", "Metrikler ve anlamları"),
            (
                "Lower is better for times, stops, CO₂, teleports and errors; higher for completed "
                "trips, recall, precision and F1.",
                "Süre, duruş, CO₂, ışınlanma ve hata metriklerinde düşük; tamamlanan yolculuk, "
                "duyarlılık, kesinlik ve F1'de yüksek değer iyidir.",
            ),
            ("Each metric has a one-line definition.", "Her metriğin tek satırlık tanımı."),
            [
                "ai/src/corridor_ai/sim/metrics.py",
                "ai/src/corridor_ai/emergency/evaluate.py",
                "ai/src/corridor_ai/forecasting/backtest.py",
            ],
            [
                {"Metric": m, "Unit": u, "Definition": d}
                for m, u, d in [
                    (
                        "Mean waiting",
                        "s/veh",
                        "Time a vehicle stands still (speed < 0.1 m/s), averaged "
                        "over vehicles that departed after the warm-up (unfinished ones included).",
                    ),
                    ("Travel time", "s/veh", "Departure to arrival (or to the end of the run)."),
                    ("Time loss", "s/veh", "Travel time minus the time at desired free speed."),
                    ("Stops", "per veh", "Number of times a vehicle comes to a halt."),
                    ("CO₂", "g/km", "SUMO HBEFA emission model, total CO₂ / total distance."),
                    (
                        "Completed trips / unfinished",
                        "veh",
                        "Vehicles that arrived / were still on the " "road at the end.",
                    ),
                    (
                        "Teleports",
                        "veh",
                        "SUMO removes a vehicle stuck for 300 s; a gridlock signal.",
                    ),
                    (
                        "Safety violation",
                        "count",
                        "Independent monitor: conflicting greens, green < 10 s "
                        "or > 60 s, yellow ≠ 3 s, all-red ≠ 1 s, wrong phase order.",
                    ),
                    (
                        "Drift",
                        "count",
                        "Seconds in which SUMO shows a different signal state than the "
                        "controller commanded.",
                    ),
                    (
                        "EV transit",
                        "s",
                        "Emergency vehicle time over the KPI route; improvement = 1 − "
                        "median(with preemption) / median(without).",
                    ),
                    (
                        "Recovered ≤ 180 s",
                        "%",
                        "Share of preemption releases after which the "
                        "intersection queue returns to the matched no-preemption run within 180 s.",
                    ),
                    ("Gridlocked run", "count", "Not every EV arrived within the 1-h horizon."),
                    (
                        "MAE / RMSE / MAPE / MASE",
                        "veh/km/lane, %, –",
                        "Forecast errors; MASE < 1 = " "better than the in-sample naive forecast.",
                    ),
                    (
                        "Precision / recall / F1",
                        "0–1",
                        "Share of alerts that were right / share of "
                        "events that were alerted / their harmonic mean.",
                    ),
                    ("95 % CI", "same as metric", "t-interval of the mean over seeds."),
                    (
                        "Wilcoxon p",
                        "–",
                        "Paired signed-rank test over the same seeds; p < 0.05 = "
                        "significant. With 10 seeds the smallest possible p is 0.002.",
                    ),
                ]
            ],
            [Col("Metric", "Metric"), Col("Unit", "Unit"), Col("Definition", "Definition")],
        )
    )
    doc.p(
        "**Seeds and demand.** Learned controllers were trained on seeds 0–2 (DQN on toy and osm_corridor: 0 only) with "
        "random demand scales 0.8–1.3 per episode, and evaluated on 10 held-out seeds "
        "(1000–1009) at demand scales 0.7 (light), 1.0 (normal) and 1.5 (peak). Signal-control "
        "runs last 1800 s (30 min) after a 300 s warm-up unless stated otherwise; emergency "
        "runs last 3600 s with 10 emergency vehicles (EVs). **Statistics.** Mean ± 95 % "
        "confidence interval over seeds; paired Wilcoxon signed-rank test on the same seeds "
        "(no multiple-comparison correction, so a single p ≈ 0.04 among many tests is weak "
        "evidence). 'Seeds won' = in how many of the 10 seeds the controller had the lower "
        "value. **Signal safety limits** for every controller: min green 10 s, max green 60 s, "
        "yellow 3 s, all-red 1 s.",
        "**Tohumlar ve talep.** Öğrenen kontrolcüler 0–2 tohumlarıyla (DQN, toy ve osm_corridor'da yalnız 0) ve her bölümde "
        "0.8–1.3 arası rastgele talep ölçeğiyle eğitildi; eğitimde görülmemiş 10 tohumda "
        "(1000–1009) 0.7 (hafif), 1.0 (normal) ve 1.5 (zirve) talep ölçeklerinde değerlendirildi. "
        "Aksi belirtilmedikçe sinyal kontrol koşuları 300 sn ısınmadan sonra 1800 sn (30 dk) "
        "sürer; acil durum koşuları 10 acil araçla (AA) 3600 sn sürer. **İstatistik.** Tohumlar "
        "üzerinden ortalama ± %95 güven aralığı; aynı tohumlarda eşleştirilmiş Wilcoxon işaretli "
        "sıra testi (çoklu karşılaştırma düzeltmesi yok; çok sayıda test arasında tek bir "
        "p ≈ 0.04 zayıf kanıttır). 'Kazanılan tohum' = 10 tohumun kaçında kontrolcünün değeri "
        "daha düşüktü. **Sinyal güvenlik sınırları** (tüm kontrolcüler): en az yeşil 10 sn, en "
        "çok yeşil 60 sn, sarı 3 sn, tümü kırmızı 1 sn.")  # fmt: skip


# ------------------------------------------------------------------ A safety
def safety_families(R: Runs) -> list[dict]:
    fam = []

    def ev_fam(label, tr, df, src, exclude=("actuated",)):
        d = df[~df.controller.isin(exclude)]
        d = d[~d.controller.str.endswith("_mean")]
        fam.append(
            {
                "Family": label,
                "tr": tr,
                "Runs": len(d),
                "Safety violations": int(d.safety_violations.sum()),
                "Drift (mismatches)": int(d.drift_mismatches.sum()),
                "Source": src,
            }
        )

    def tr_fam(label, tr, runs, src):
        eps = pd.concat([episodes(r["dir"]) for r in runs])
        fam.append(
            {
                "Family": label,
                "tr": tr,
                "Runs": len(eps),
                "Safety violations": int(eps.sim_safety_violations.sum()),
                "Drift (mismatches)": int(eps.sim_drift_mismatches.sum()),
                "Source": src,
            }
        )

    def em_fam(label, tr, dirs):
        runs = pd.concat([load_corridor(d)["runs"] for d in dirs])
        fam.append(
            {
                "Family": label,
                "tr": tr,
                "Runs": len(runs),
                "Safety violations": int(runs.safety_violations.sum()),
                "Drift (mismatches)": int(runs.drift.sum()),
                "Source": ", ".join(sorted({rel(d.parent) for d in dirs})),
            }
        )

    T = R.train_runs
    tr_fam(
        "301a smoke training (episodes)",
        "301a deneme eğitimi (bölüm)",
        [r for r in T if r["family"] == "301a_smoke"],
        "ai/runs/ppo_ippo/toy_corridor/301a_*",
    )
    ev_fam(
        "301a evaluation (toy, 1.0)",
        "301a değerlendirme (toy, 1.0)",
        R.b301a,
        "ai/runs/eval/toy_corridor/301a_smoke",
    )
    tr_fam(
        "302 OSM smoke training (episodes)",
        "302 OSM deneme eğitimi (bölüm)",
        [r for r in T if r["family"] == "302_osm_smoke"],
        "ai/runs/ppo_ippo/osm_corridor/302_*",
    )
    tr_fam(
        "301b training, IPPO 6 runs + DQN 2 runs (episodes)",
        "301b eğitimi, IPPO 6 + DQN 2 koşu (bölüm)",
        [r for r in T if r["family"] in ("301b_ippo", "301b_dqn")],
        "ai/runs/{ppo_ippo,dqn}/*/301b_*",
    )
    ev_fam(
        "301b evaluation (2 fixtures × 3 demands × 6 controllers × 10 seeds)",
        "301b değerlendirme (2 fikstür × 3 talep × 6 kontrolcü × 10 tohum)",
        R.b301b,
        "ai/runs/eval/*/301b_final",
    )
    ev_fam(
        "301b 1-h horizon diagnostic (OSM, 1.0)",
        "301b 1 sa ufuk tanılaması (OSM, 1.0)",
        R.h3600,
        "ai/runs/eval/osm_corridor/301b_horizon3600",
    )
    sw = R.sweep.rename(columns={"drift_mismatches": "drift_mismatches"})
    fam.append({"Family": "Webster saturation-flow sweep", "tr": "Webster doygunluk akımı "
                "taraması", "Runs": len(sw), "Safety violations": int(sw.safety_violations.sum()),
                "Drift (mismatches)": int(sw.drift_mismatches.sum()),
                "Source": "ai/runs/eval/webster_sensitivity"})  # fmt: skip
    tr_fam(
        "IPPO 1-h training (episodes)",
        "IPPO 1 sa eğitimi (bölüm)",
        [r for r in T if r["family"] == "ippo1h"],
        "ai/runs/ppo_ippo/*/ippo1h_*",
    )
    if len(R.ippo1h):
        ev_fam(
            "IPPO 1-h evaluation (1-h horizon)",
            "IPPO 1 sa değerlendirme (1 sa ufuk)",
            R.ippo1h,
            "ai/runs/eval/*/ippo1h_final",
        )
    tr_fam(
        "v1 training, IPPO 3 runs + DQN 3 runs (episodes)",
        "v1 eğitimi, IPPO 3 + DQN 3 koşu (bölüm)",
        R.v1_train,
        "ai/runs/{ppo_ippo,dqn}/osm_corridor_v1/v1six_*",
    )
    ev_fam(
        "v1 evaluation, 1-h horizon (3 demands × 8 controllers × 10 seeds)",
        "v1 değerlendirme, 1 sa ufuk (3 talep × 8 kontrolcü × 10 tohum)",
        R.v1,
        "ai/runs/eval/osm_corridor_v1/v1six_final",
    )
    # v0.3: morning peaks, IPPO stall probe and the 302 rerun on v1
    ev_fam(
        "v1 morning peaks, 1-h horizon (2 peaks × 8 controllers × 10 seeds)",
        "v1 sabah zirveleri, 1 sa ufuk (2 zirve × 8 kontrolcü × 10 tohum)",
        v1b.load_peaks(),
        v1b.SRC_PEAK,
    )
    tr_fam(
        "IPPO stall probe on am_peak_stress, 3 runs (episodes)",
        "am_peak_stress'te IPPO durma denemesi, 3 koşu (bölüm)",
        [{"dir": d} for d in v1b.probe_dirs()],
        f"ai/runs/ppo_ippo/{v1b.FX}_am_peak_stress/{v1b.TAG}_probe_ppo_seed*",
    )
    em_fam(
        "302 on v1 (4 bases × 2 demands × yield/no-yield × 6/11 lights)",
        "v1'de 302 (4 temel × 2 talep × yol veren/vermeyen × 6/11 ışık)",
        [v1b.run_dir(v, li) for v in v1b.VARIANTS for li in v1b.LIGHTS],
    )
    E = RUNS_DIR / "emergency"
    em_fam(
        "302 acceptance (first run, no hold budget)",
        "302 kabul (ilk koşu, tutma bütçesiz)",
        sorted(E.glob("*/302_acceptance_v1_no_hold_budget")),
    )
    em_fam("302 acceptance", "302 kabul", sorted(E.glob("*/302_acceptance")))
    em_fam(
        "302 rerun matrix (guard on)",
        "302 yeniden koşu matrisi (koruma açık)",
        sorted(E.glob("*/302r_*yield/final")),
    )
    em_fam(
        "302 rerun, guard off (OSM)",
        "302 yeniden koşu, koruma kapalı (OSM)",
        sorted(E.glob("osm_corridor/302r_*_guard_off/final")),
    )
    em_fam(
        "302 empty-corridor ceiling",
        "302 boş koridor tavanı",
        sorted(E.glob("*/302r_*/empty_corridor")),
    )
    em_fam(
        "302 debug seeds (guard, exit variants, timing)",
        "302 hata ayıklama tohumları",
        sorted([*E.glob("*/debug_*/merged"), *E.glob("*/timing_*"), E / "toy_corridor/debug"]),
    )
    days = [
        json.loads(p.read_text("utf-8"))
        for p in sorted((RUNS_DIR / "forecasting/toy_28d").glob("manifest_day*.json"))
    ]
    fam.append({"Family": "303 simulated detector days", "tr": "303 simüle dedektör günleri",
                "Runs": len(days), "Safety violations": int(sum(d["safety_violations"] for d in days)),
                "Drift (mismatches)": int(sum(d["drift_mismatches"] for d in days)),
                "Source": "ai/runs/forecasting/toy_28d/manifest_day*.json"})  # fmt: skip
    for v in ("synthetic_v1", "synthetic_v2"):
        ms = [
            json.loads(p.read_text("utf-8"))
            for p in sorted((RUNS_DIR / "decision_support" / v).glob("scenario_*/manifest.json"))
        ]
        fam.append(
            {
                "Family": f"303 synthetic log scenarios ({v})",
                "tr": f"303 sentetik log " f"senaryoları ({v})",
                "Runs": len(ms),
                "Safety violations": int(sum(m["safety_violations"] for m in ms)),
                "Drift (mismatches)": int(sum(m["drift_mismatches"] for m in ms)),
                "Source": f"ai/runs/decision_support/{v}/scenario_*/manifest.json",
            }
        )
    return fam


def sec_safety(doc: Doc, R: Runs, args, facts: dict) -> None:
    doc.h(
        2,
        "3. Correctness and safety (all experiment families)",
        "3. Doğruluk ve güvenlik (tüm deney aileleri)",
    )
    proto = json.loads((RUNS_DIR / "reporting/prototype_drift.json").read_text("utf-8"))
    sm = R.b301a[R.b301a.controller == "actuated"]
    rows = [
        {"Layer": "Legacy prototype (setPhase, not pinned)", "Checks": proto["checks"],
         "Phase mismatches": proto["mismatches"],
         "Share (%)": 100 * proto["mismatches"] / proto["checks"],
         "Yellow / all-red": "6 s / none", "Source": "ai/runs/reporting/prototype_drift.json"},
        {"Layer": "New signal layer (phase machine), drift regression test",
         "Checks": "3600 s × 2 fixtures × 5 modes", "Phase mismatches": 0, "Share (%)": 0.0,
         "Yellow / all-red": "3 s / 1 s",
         "Source": "ai/tests/integration/test_no_phase_drift.py (see A4)"},
        {"Layer": "New signal layer, every evaluation and training run in this report",
         "Checks": f"{sum(f['Runs'] for f in facts['safety'])} runs/episodes",
         "Phase mismatches": sum(f["Drift (mismatches)"] for f in facts["safety"]),
         "Share (%)": 0.0, "Yellow / all-red": "3 s / 1 s", "Source": "Table A2"},
        {"Layer": "SUMO actuated programs (reference, 301a)", "Checks": f"{len(sm)} runs",
         "Phase mismatches": "n/a (SUMO drives the lights)",
         "Share (%)": float("nan"), "Yellow / all-red": f"{sm.safety_violations.mean():.0f} "
         "violations per run", "Source": "ai/runs/eval/toy_corridor/301a_smoke"},
    ]  # fmt: skip
    doc.table(Table(
        "A1_prototype_vs_new", ("Prototype vs new signal layer: does the controller really "
                                "control the lights?",
                                "Prototip ile yeni sinyal katmanı: kontrolcü ışıkları gerçekten "
                                "kontrol ediyor mu?"),
        ("A phase mismatch is a moment when the light SUMO shows differs from what the "
         "controller believes it set.",
         "Faz uyumsuzluğu, SUMO'nun gösterdiği ışığın kontrolcünün ayarladığını sandığı ışıktan "
         "farklı olduğu andır."),
        (f"In the old prototype the controller was out of sync in {proto['mismatches']} of "
         f"{proto['checks']} checks ({100 * proto['mismatches'] / proto['checks']:.0f} %), so its "
         "old results did not measure the learned policy. The new layer has 0 mismatches "
         "everywhere.",
         f"Eski prototipte kontrolcü {proto['checks']} kontrolün {proto['mismatches']}'ünde "
         f"(%{100 * proto['mismatches'] / proto['checks']:.0f}) senkron dışıydı; bu yüzden eski "
         "sonuçlar öğrenilen politikayı ölçmüyordu. Yeni katmanda her yerde 0 uyumsuzluk var."),
        ["ai/runs/reporting/prototype_drift.json", "ai/runs/eval/toy_corridor/301a_smoke"],
        rows,
        [Col("Layer", "Layer"), Col("Checks", "Checks"), Col("Phase mismatches", "Phase mismatches"),
         Col("Share (%)", "Share (%)", "{:.0f}"), Col("Yellow / all-red", "Yellow / all-red")],
        note=(f"Re-measured for this report with `python -m corridor_ai.reporting.prototype_drift` "
              f"({proto['sim_s']} s, keep-only, {proto['agents']} agents, {proto['wall_s']} s wall "
              "time); identical to the value in ai/docs/signal_control.md.",
              "Bu rapor için `python -m corridor_ai.reporting.prototype_drift` ile yeniden "
              f"ölçüldü ({proto['sim_s']} sn, yalnız 'koru', {proto['agents']} ajan, "
              f"{proto['wall_s']} sn); ai/docs/signal_control.md'deki değerle aynı.")))  # fmt: skip
    fam = facts["safety"]
    tot_runs = sum(f["Runs"] for f in fam)
    doc.table(Table(
        "A2_safety_by_family", ("Safety violations and drift in every experiment family",
                                "Her deney ailesinde güvenlik ihlali ve kayma"),
        ("One row per family; 'Runs' counts simulation runs (or training episodes where "
         "stated). SUMO's actuated reference is excluded (see A1).",
         "Her satır bir deney ailesi; 'Koşu' simülasyon koşularını (belirtilen yerde eğitim "
         "bölümlerini) sayar. SUMO'nun uyarmalı referansı hariçtir (bkz. A1)."),
        (f"Across {tot_runs} runs and training episodes, the independent monitor counted "
         f"{sum(f['Safety violations'] for f in fam)} safety violations and "
         f"{sum(f['Drift (mismatches)'] for f in fam)} drift mismatches.",
         f"Toplam {tot_runs} koşu ve eğitim bölümünde bağımsız izleyici "
         f"{sum(f['Safety violations'] for f in fam)} güvenlik ihlali ve "
         f"{sum(f['Drift (mismatches)'] for f in fam)} kayma saydı."),
        ["see 'Source' column"],
        fam + [{"Family": "Total", "tr": "Toplam", "Runs": tot_runs,
                "Safety violations": sum(f["Safety violations"] for f in fam),
                "Drift (mismatches)": sum(f["Drift (mismatches)"] for f in fam), "Source": ""}],
        [Col("Family", "Family"), Col("Runs", "Runs", "{:,}"),
         Col("Safety violations", "Safety violations"),
         Col("Drift (mismatches)", "Drift (mismatches)"), Col("Source", "Source")]))  # fmt: skip
    hist = facts["history"]
    if hist:
        doc.table(Table(
            "A3_tests_history", ("Size of the ai test suite after each merged PR",
                                 "Her birleştirilen PR sonrası ai test paketinin boyutu"),
            ("Counted by collecting the tests at each merge commit on develop (nothing is run); "
             "'Stated in PR' is the number in the PR description.",
             "develop'taki her birleştirme commit'inde testler toplanarak sayıldı (çalıştırılmadı); "
             "'PR'da belirtilen' PR açıklamasındaki sayıdır."),
            (f"The suite grew from {hist[0]['total']} to {hist[-1]['total']} tests. PR "
             "descriptions that differ from the measured count quote the branch before sibling "
             "PRs were merged.",
             f"Paket {hist[0]['total']}'den {hist[-1]['total']} teste büyüdü. Ölçülenden farklı "
             "PR sayıları, kardeş PR'lar birleştirilmeden önceki dalı belirtir."),
            ["git history of develop", "gh pr view <n>"],
            hist,
            [Col("pr", "PR", "#{}"), Col("date", "Date"), Col("commit", "Commit"),
             Col("unit", "Unit tests"), Col("sumo", "SUMO tests"), Col("total", "Total"),
             Col("stated", "Stated in PR")]))  # fmt: skip
    cur = facts.get("tests_now")
    if cur:
        rows = [{"Suite": k, **v} for k, v in cur.items()]
        doc.table(Table(
            "A4_tests_current", ("Current test run on this branch",
                                 "Bu daldaki güncel test koşusu"),
            ("'unit' runs without SUMO (also in CI); 'sumo' needs SUMO and includes the drift "
             "regression test.",
             "'unit' SUMO olmadan çalışır (CI'da da); 'sumo' SUMO gerektirir ve kayma regresyon "
             "testini içerir."),
            (f"{sum(r['passed'] for r in rows)} of {sum(r['tests'] for r in rows)} tests pass "
             f"({sum(r['failures'] + r['errors'] for r in rows)} failed).",
             f"{sum(r['tests'] for r in rows)} testin {sum(r['passed'] for r in rows)}'i geçti "
             f"({sum(r['failures'] + r['errors'] for r in rows)} başarısız)."),
            ["cd ai && python -m pytest tests -m 'not sumo' / -m sumo"],
            rows,
            [Col("Suite", "Suite"), Col("tests", "Total"), Col("passed", "Passed"),
             Col("failures", "Failed"), Col("skipped", "Skipped"),
             Col("time_s", "Time (s)", "{:.0f}")]))  # fmt: skip


# --------------------------------------------------------------------- B 301
def sec_301(doc: Doc, R: Runs, facts: dict, figdir: Path) -> None:
    doc.h(2, "4. TASK-301: adaptive signal control", "4. TASK-301: uyarlanabilir sinyal kontrolü")
    sec_v1(doc, R, facts, figdir)
    # ---- 301a
    doc.h(
        3,
        "4.2 301a smoke run (toy, 20 training episodes)",
        "4.2 301a deneme koşusu (toy, 20 eğitim bölümü)",
    )
    d = R.b301a
    rows = metric_rows(d, ["fixed_time", "webster", "ppo", "actuated"])
    for r in rows:
        r["safety_violations"] = float(d[d.controller == r["controller"]].safety_violations.mean())
        r["_nobold"] = r["controller"] == "actuated"  # reference only, breaks the safety limits
    ft = d[d.controller == "fixed_time"].mean_waiting_time_s.mean()
    wb = d[d.controller == "webster"].mean_waiting_time_s.mean()
    pp = d[d.controller == "ppo"].mean_waiting_time_s.mean()
    doc.table(Table(
        "B1_301a_smoke", ("301a: IPPO after only 20 training episodes vs baselines (toy, "
                          "demand 1.0, 10 seeds, 30 min)",
                          "301a: yalnız 20 eğitim bölümünden sonra IPPO ile temel yöntemler (toy, "
                          "talep 1.0, 10 tohum, 30 dk)"),
        ("Each row is a controller; values are mean ± 95 % CI over 10 seeds; bold = best value "
         "among the safety-compliant controllers (SUMO actuated is a reference only).",
         "Her satır bir kontrolcü; değerler 10 tohumda ortalama ± %95 GA; kalın = güvenlik "
         "sınırlarına uyan kontrolcüler arasında en iyi değer (SUMO uyarmalı yalnız referans)."),
        (f"Even a 20-episode policy cuts waiting from {ft:.1f} s (fixed-time) to {pp:.1f} s, "
         f"but is still behind Webster ({wb:.1f} s). SUMO's actuated programs barely beat "
         "fixed-time and break the safety limits in every run.",
         f"20 bölümlük politika bile beklemeyi {ft:.1f} sn'den (sabit süreli) {pp:.1f} sn'ye "
         f"düşürüyor, ancak Webster'ın ({wb:.1f} sn) gerisinde. SUMO'nun uyarmalı programları "
         "sabit süreliyi zar zor geçiyor ve her koşuda güvenlik sınırlarını ihlal ediyor."),
        ["ai/runs/eval/toy_corridor/301a_smoke/results.csv"], rows,
        metric_cols(False, ["mean_waiting_time_s", "mean_travel_time_s", "mean_stops",
                            "co2_g_per_km", "arrived"])
        + [Col("safety_violations", "Safety violations", "{:.0f}")], group="group"))  # fmt: skip
    # ---- 301b
    doc.h(
        3,
        "4.3 301b full comparison (both fixtures × demand 0.7 / 1.0 / 1.5)",
        "4.3 301b tam karşılaştırma (iki fikstür × talep 0.7 / 1.0 / 1.5)",
    )
    b = R.b301b
    doc.p(
        "Training: IPPO 3 seeds × 300 episodes, DQN 1 seed × 150 episodes, all on 30-min "
        "episodes. Evaluation: 10 held-out seeds, 30 min after warm-up. 'IPPO' = per-seed mean "
        "of the three IPPO policies (single seeds in the appendix). SUMO actuated was only "
        "measured in 301a (toy, 1.0) and is not repeated here.",
        "Eğitim: IPPO 3 tohum × 300 bölüm, DQN 1 tohum × 150 bölüm, hepsi 30 dk'lık bölümlerle. "
        "Değerlendirme: görülmemiş 10 tohum, ısınmadan sonra 30 dk. 'IPPO' = üç IPPO "
        "politikasının tohum bazında ortalaması (tek tohumlar ekte). SUMO uyarmalı yalnız "
        "301a'da (toy, 1.0) ölçüldü ve burada tekrarlanmadı.")  # fmt: skip
    for fx in FIXTURES:
        sub = b[b.fixture == fx]
        rows = metric_rows(sub, MAIN)
        w = {(r["scale"], r["controller"]): r["mean_waiting_time_s"] for r in rows}
        if fx == "toy_corridor":
            what = (f"On toy every controller beats the untuned fixed-time plan by 80–86 % in "
                    f"waiting. Against Webster the learned policies are close: at demand 1.0 "
                    f"Webster {w[(1.0, 'webster')]:.1f} s, IPPO {w[(1.0, 'ippo_mean')]:.1f} s, "
                    f"DQN {w[(1.0, 'dqn_s0')]:.1f} s.",
                    f"Toy'da her kontrolcü ayarsız sabit süreli planı beklemede %80–86 geçiyor. "
                    f"Webster'a karşı öğrenen politikalar yakın: talep 1.0'da Webster "
                    f"{w[(1.0, 'webster')]:.1f} sn, IPPO {w[(1.0, 'ippo_mean')]:.1f} sn, DQN "
                    f"{w[(1.0, 'dqn_s0')]:.1f} sn.")  # fmt: skip
        else:
            what = (f"On OSM the learned policies are best at light and normal demand (DQN "
                    f"{w[(1.0, 'dqn_s0')]:.1f} s vs fixed-time {w[(1.0, 'fixed_time')]:.1f} s at "
                    f"1.0). At peak (1.5) the network is oversaturated for every controller "
                    f"(hundreds of unfinished vehicles) and no learned controller beats "
                    f"fixed-time.",
                    f"OSM'de öğrenen politikalar hafif ve normal talepte en iyisi (1.0'da DQN "
                    f"{w[(1.0, 'dqn_s0')]:.1f} sn, sabit süreli {w[(1.0, 'fixed_time')]:.1f} sn). "
                    f"Zirvede (1.5) ağ her kontrolcü için aşırı doygun (yüzlerce bitmeyen araç) "
                    f"ve hiçbir öğrenen kontrolcü sabit süreliyi geçemiyor.")  # fmt: skip
        doc.table(Table(
            f"B2_301b_{FIX_SHORT[fx].lower()}",
            (f"301b: all traffic metrics per controller and demand ({fx}, 10 seeds, 30 min)",
             f"301b: kontrolcü ve talebe göre tüm trafik metrikleri ({fx}, 10 tohum, 30 dk)"),
            ("Rows grouped by demand; mean ± 95 % CI over 10 seeds; bold = best value within "
             "each demand level.",
             "Satırlar talebe göre gruplu; 10 tohumda ortalama ± %95 GA; kalın = her talep "
             "düzeyindeki en iyi değer."),
            what, [f"ai/runs/eval/{fx}/301b_final/results.csv"], rows, metric_cols(False),
            group="group"))  # fmt: skip
    doc.figure("F01_301b_waiting", F.waiting_bars(
        b, MAIN, figdir / "F01_301b_waiting.png",
        "Mean waiting time per controller (301b, 10 held-out seeds, 30 min)"),
        ("Mean waiting time per vehicle ± 95 % CI, per fixture (toy_corridor, osm_corridor) and "
         "demand scale. † OSM at 1.5 is oversaturated for every controller. " + PH[0],
         "Fikstür (toy_corridor, osm_corridor) ve talep ölçeğine göre araç başına ortalama bekleme "
         "± %95 GA. † OSM 1.5'te her kontrolcü için aşırı doygun. " + PH[1]))  # fmt: skip
    srows = sig_rows(b, ["webster", "ippo_mean", "dqn_s0"], ["fixed_time", "webster"])
    facts["301b_sig"] = srows
    doc.table(Table(
        "B3_301b_significance", ("301b: learned controllers vs fixed-time and vs Webster "
                                 "(paired over 10 seeds)",
                                 "301b: öğrenen kontrolcüler ile sabit süreli ve Webster "
                                 "(10 tohumda eşleştirilmiş)"),
        ("Δ = change of the mean (negative = better); * = Wilcoxon p < 0.05; 'seeds won' = "
         "seeds where the controller was lower.",
         "Δ = ortalamadaki değişim (negatif = daha iyi); * = Wilcoxon p < 0.05; 'kazanılan "
         "tohum' = kontrolcünün daha düşük olduğu tohumlar."),
        ("Versus fixed-time the learned controllers win 10/10 seeds everywhere except OSM 1.0 "
         "(IPPO not significant) and OSM 1.5 (all worse). Versus Webster they lose slightly on "
         "toy (IPPO +8–9 %) and win clearly on OSM at 0.7 and 1.0.",
         "Sabit süreliye karşı öğrenen kontrolcüler OSM 1.0 (IPPO anlamlı değil) ve OSM 1.5 "
         "(hepsi daha kötü) dışında her yerde 10/10 tohum kazanıyor. Webster'a karşı toy'da "
         "hafifçe kaybediyor (IPPO +%8–9), OSM'de 0.7 ve 1.0'da açıkça kazanıyorlar."),
        ["ai/runs/eval/*/301b_final/results.csv"],
        [r for r in srows if r["controller"] != "webster" or r["vs"] == "Fixed-time"],
        SIG_COLS))  # fmt: skip
    doc.figure(
        "F02_301b_heatmap",
        F.improvement_heatmap(
            b, ["webster", "ippo_mean", "dqn_s0"], figdir / "F02_301b_heatmap.png"
        ),
        (
            "Change of mean waiting (%) vs fixed-time (left) and vs Webster (right) per controller, "
            "fixture (toy_corridor, osm_corridor) and demand; * = significant. " + PH[0],
            "Sabit süreliye (sol) ve Webster'a (sağ) göre ortalama beklemedeki değişim (%), "
            "kontrolcü, fikstür (toy_corridor, osm_corridor) ve talebe göre; * = anlamlı. " + PH[1],
        ),
    )
    sec_learning(doc, R, facts, figdir)
    sec_horizon(doc, R, facts, figdir)
    sec_webster(doc, R, facts, figdir)


def sec_learning(doc: Doc, R: Runs, facts: dict, figdir: Path) -> None:
    doc.h(3, "4.4 Learning curves (every training run)", "4.4 Öğrenme eğrileri (her eğitim koşusu)")
    rows, curves = [], {}
    for r in R.train_runs:
        tb = tb_scalars(r["dir"])
        ep = episodes(r["dir"])
        r["tb"] = tb
        w = tb.get("eval/mean_waiting_time_s", pd.Series(dtype=float)).dropna()
        ret = tb.get("eval/episode_return_mean", pd.Series(dtype=float)).dropna()
        horizon = 3600 if r["family"] == "ippo1h" else 1800
        rows.append({
            "Run": r["run"], "fixture": r["fixture"], "Algorithm": r["algo"],
            "Training": FAMILY_NAMES[r["family"]][0], "Episodes": len(ep),
            "Horizon (s)": horizon,
            "w0": w.iloc[0] if len(w) else np.nan, "w5": w.iloc[-5:].mean() if len(w) else np.nan,
            "w5min": w.iloc[-5:].min() if len(w) else np.nan,
            "w5max": w.iloc[-5:].max() if len(w) else np.nan,
            "r0": ret.iloc[0] if len(ret) else np.nan, "r5": ret.iloc[-5:].mean() if len(ret) else np.nan,
            "Training wall time (min)": ep.wall_s.sum() / 60,
            "safety": int(ep.sim_safety_violations.sum()),
        })  # fmt: skip
        curves.setdefault((r["fixture"], r["family"]), []).append(tb)
    rows.sort(
        key=lambda x: (
            x["fixture"],
            list(FAMILY_NAMES).index(
                next(k for k, v in FAMILY_NAMES.items() if v[0] == x["Training"])
            ),
            x["Run"],
        )
    )
    facts["learning"] = rows
    doc.table(Table(
        "B4_learning_summary", ("Every training run: deterministic evaluation on fixed seed 999 "
                                "at the start and at the end of training",
                                "Her eğitim koşusu: eğitimin başında ve sonunda sabit tohum "
                                "999'da deterministik değerlendirme"),
        ("'First eval' = first evaluation during training; 'last 5' = mean (min–max) of the "
         "last five evaluations. 1-h runs are evaluated on 1-h episodes, so their absolute "
         "values are not comparable with 30-min runs.",
         "'İlk değ.' = eğitim sırasındaki ilk değerlendirme; 'son 5' = son beş değerlendirmenin "
         "ortalaması (min–maks). 1 sa koşuları 1 sa bölümlerde değerlendirilir; mutlak değerleri "
         "30 dk koşularıyla karşılaştırılamaz."),
        ("Every run ends better than its first evaluation. The 30-min runs flatten (last-5 "
         "spread within a few seconds); the OSM 1-h runs stay noisy (last-5 range up to 30 s), "
         "a sign of the unstable learning under high demand shown in Table B8.",
         "Her koşu ilk değerlendirmesinden daha iyi bitiyor. 30 dk koşuları düzleşiyor (son 5 "
         "değerlendirme birkaç saniye içinde); OSM 1 sa koşuları gürültülü kalıyor (son 5 aralığı "
         "30 sn'ye kadar); bu, Tablo B8'deki yüksek talepte kararsız öğrenmenin bir işareti."),
        ["ai/runs/{ppo_ippo,dqn}/<fixture>/<run>/ (TensorBoard events, episodes.csv)"], rows,
        [Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]), Col("Run", "Run"),
         Col("Algorithm", "Algorithm"), Col("Episodes", "Episodes"),
         Col("Horizon (s)", "Horizon (s)"),
         Col("w0", "First eval waiting (s)", "{:.1f}"),
         Col("w5", "Last 5 evals waiting (s)",
             lambda r: f"{r['w5']:.1f} ({r['w5min']:.1f}–{r['w5max']:.1f})"),
         Col("r0", "First eval return", "{:.1f}"), Col("r5", "Last 5 evals return", "{:.1f}"),
         Col("Training wall time (min)", "Training wall time (min)", "{:.0f}")]))  # fmt: skip
    lab = {"301a_smoke": "IPPO smoke 301a", "302_osm_smoke": "IPPO smoke 302",
           "301b_ippo": "IPPO 301b (30-min)", "301b_dqn": "DQN 301b (30-min)",
           "ippo1h": "IPPO 1-h"}  # fmt: skip
    col = {"IPPO smoke 301a": "#CC79A7", "IPPO smoke 302": "#CC79A7",
           "IPPO 301b (30-min)": F.COLORS["ippo_mean"], "DQN 301b (30-min)": F.COLORS["dqn_s0"],
           "IPPO 1-h": F.COLORS["ippo1h_mean"]}  # fmt: skip
    n = 3
    for fx in FIXTURES:
        cv = {lab[f]: curves[(fx, f)] for f in ("301a_smoke", "302_osm_smoke", "301b_ippo",
                                                 "301b_dqn") if (fx, f) in curves}  # fmt: skip
        fid = f"F0{n}_learning_{FIX_SHORT[fx].lower()}_30min"
        doc.figure(fid, F.learning_curves(cv, figdir / f"{fid}.png",
                                          f"Learning curves, {fx}: 30-min training episodes",
                                          col),
                   (f"Return and mean waiting on the fixed evaluation seed during training, "
                    f"{fx} (30-min episodes): smoke run, IPPO (3 seeds, band = min–max) and "
                    f"DQN. " + PH[0],
                    f"Eğitim sırasında sabit değerlendirme tohumunda ödül ve ortalama bekleme, "
                    f"{fx} (30 dk bölüm): deneme koşusu, IPPO (3 tohum, bant = min–maks) ve "
                    f"DQN. " + PH[1]))  # fmt: skip
        n += 1
    cv = {f"IPPO 1-h, {FIX_SHORT[fx]}": curves[(fx, "ippo1h")] for fx in FIXTURES
          if (fx, "ippo1h") in curves}  # fmt: skip
    if cv:
        fid = f"F0{n}_learning_ippo1h"
        doc.figure(
            fid,
            F.learning_curves(
                cv,
                figdir / f"{fid}.png",
                "Learning curves: IPPO retrained on 1-h episodes",
                {"IPPO 1-h, toy": F.COLORS["ippo1h_mean"], "IPPO 1-h, OSM": "#0072B2"},
            ),
            (
                "Return and mean waiting on the fixed evaluation seed (1-h evaluation episodes) "
                "during the IPPO 1-h retraining, toy_corridor and osm_corridor, 3 seeds each. "
                + PH[0],
                "IPPO 1 sa yeniden eğitimi sırasında sabit değerlendirme tohumunda (1 sa bölüm) ödül "
                "ve ortalama bekleme, toy_corridor ve osm_corridor, her biri 3 tohum. " + PH[1],
            ),
        )


def kl_rows(R: Runs) -> tuple[list[dict], dict]:
    rows, series = [], {}
    bins = [(0.0, 1.0, "< 1.0"), (1.0, 1.15, "1.0–1.15"), (1.15, 9, "> 1.15")]
    for fx in FIXTURES:
        for fam, label in (("301b_ippo", "30-min-trained (301b)"), ("ippo1h", "1-h-trained")):
            runs = [r for r in R.train_runs if r["fixture"] == fx and r["family"] == fam]
            if not runs:
                continue
            ep = pd.concat([episodes(r["dir"]) for r in runs], ignore_index=True)
            if fx == "osm_corridor":
                series[label] = ep
            for lo, hi, bl in bins:
                s = ep[(ep.scale >= lo) & (ep.scale < hi)]
                rows.append({"fixture": fx, "Training": label, "Demand bin": bl,
                             "Episodes": len(s), "kl": 100 * (s.approx_kl < 1e-4).mean(),
                             "vl": s.value_loss.median(), "tp": s.sim_teleports.mean(),
                             "group": f"{fx}{bl}"})  # fmt: skip
    return rows, series


def sec_horizon(doc: Doc, R: Runs, facts: dict, figdir: Path) -> None:
    doc.h(
        3,
        "4.5 1-hour horizon: 30-min-trained vs 1-h-trained IPPO",
        "4.5 1 saatlik ufuk: 30 dk ile eğitilmiş ve 1 sa ile eğitilmiş IPPO",
    )
    h = R.h3600
    rows = metric_rows(h, ["fixed_time", "ippo_s0", "ippo_s1", "ippo_s2", "dqn_s0"])
    hw = {r["controller"]: r for r in rows}
    doc.table(Table(
        "B5_horizon3600_diagnostic", ("Diagnostic that triggered the retraining: 301b policies "
                                      "run for 1 h instead of 30 min (OSM, demand 1.0, no EVs)",
                                      "Yeniden eğitimi başlatan tanılama: 301b politikaları 30 dk "
                                      "yerine 1 sa koşuldu (OSM, talep 1.0, AA yok)"),
        ("Same seeds 1000–1009 as 301b, horizon 3600 s; mean ± 95 % CI; bold = best.",
         "301b ile aynı 1000–1009 tohumları, ufuk 3600 sn; ortalama ± %95 GA; kalın = en iyi."),
        (f"Over 1 h all three 30-min-trained IPPO policies are worse than fixed-time (waiting "
         f"{min(hw[c]['mean_waiting_time_s'] for c in ('ippo_s0', 'ippo_s1', 'ippo_s2')):.0f}–"
         f"{max(hw[c]['mean_waiting_time_s'] for c in ('ippo_s0', 'ippo_s1', 'ippo_s2')):.0f} s "
         f"vs {hw['fixed_time']['mean_waiting_time_s']:.0f} s) and leave more vehicles "
         f"unfinished; DQN stays better ({hw['dqn_s0']['mean_waiting_time_s']:.0f} s).",
         f"1 saatte 30 dk ile eğitilmiş üç IPPO politikasının hepsi sabit süreliden kötü "
         f"(bekleme "
         f"{min(hw[c]['mean_waiting_time_s'] for c in ('ippo_s0', 'ippo_s1', 'ippo_s2')):.0f}–"
         f"{max(hw[c]['mean_waiting_time_s'] for c in ('ippo_s0', 'ippo_s1', 'ippo_s2')):.0f} sn, "
         f"sabit süreli {hw['fixed_time']['mean_waiting_time_s']:.0f} sn) ve daha çok aracı "
         f"bitiremiyor; DQN daha iyi kalıyor ({hw['dqn_s0']['mean_waiting_time_s']:.0f} sn)."),
        ["ai/runs/eval/osm_corridor/301b_horizon3600/*/results.csv"], rows,
        metric_cols(False, ["mean_waiting_time_s", "mean_travel_time_s", "arrived",
                            "unfinished", "teleports"]), group="group"))  # fmt: skip
    d = R.ippo1h
    if d.empty:
        doc.p(
            "IPPO 1-h evaluation: **not measured** (no output found).",
            "IPPO 1 sa değerlendirmesi: **ölçülmedi** (çıktı bulunamadı).",
        )
        return
    ctr = ["fixed_time", "webster", "ippo301b_mean", "ippo1h_mean", "dqn_s0"]
    rows = metric_rows(d, ctr)
    facts["ippo1h_rows"] = rows
    g = {(r["fixture"], r["scale"], r["controller"]): r for r in rows}
    o = lambda c: g[("osm_corridor", 1.0, c)]["mean_waiting_time_s"]  # noqa: E731
    doc.p(
        "**Retraining.** IPPO was retrained from scratch on 1-h episodes (3 seeds × 300 "
        "episodes per fixture, 3600 s horizon, otherwise the 301b settings) and evaluated "
        "together with the 301b policies over 1 h on the same 10 seeds and 3 demand levels.",
        "**Yeniden eğitim.** IPPO sıfırdan 1 sa'lik bölümlerle yeniden eğitildi (fikstür başına "
        "3 tohum × 300 bölüm, 3600 sn ufuk, diğer ayarlar 301b ile aynı) ve 301b politikalarıyla "
        "birlikte aynı 10 tohum ve 3 talep düzeyinde 1 sa boyunca değerlendirildi.")  # fmt: skip
    doc.table(Table(
        "B6_ippo1h_metrics", ("1-h evaluation: 30-min-trained vs 1-h-trained IPPO, with "
                              "baselines and DQN (both fixtures, 10 seeds, 3600 s)",
                              "1 sa değerlendirme: 30 dk ve 1 sa ile eğitilmiş IPPO, temel "
                              "yöntemler ve DQN ile (iki fikstür, 10 tohum, 3600 sn)"),
        ("Rows grouped by fixture and demand; IPPO rows are the per-seed mean of 3 policies; "
         "mean ± 95 % CI; bold = best within each group.",
         "Satırlar fikstür ve talebe göre gruplu; IPPO satırları 3 politikanın tohum bazında "
         "ortalaması; ortalama ± %95 GA; kalın = her gruptaki en iyi."),
        (f"Retraining on 1-h episodes did not fix the problem on OSM at normal demand: the "
         f"1-h-trained IPPO waits {o('ippo1h_mean'):.0f} s vs {o('ippo301b_mean'):.0f} s for the "
         f"30-min-trained one and {o('fixed_time'):.0f} s for fixed-time; DQN "
         f"({o('dqn_s0'):.0f} s) remains the best controller over 1 h.",
         f"1 sa'lik bölümlerle yeniden eğitim OSM'de normal talepte sorunu çözmedi: 1 sa ile "
         f"eğitilmiş IPPO {o('ippo1h_mean'):.0f} sn, 30 dk ile eğitilmiş "
         f"{o('ippo301b_mean'):.0f} sn, sabit süreli {o('fixed_time'):.0f} sn bekliyor; DQN "
         f"({o('dqn_s0'):.0f} sn) 1 saatte de en iyi kontrolcü."),
        ["ai/runs/eval/*/ippo1h_final/results.csv"], rows,
        metric_cols(True, ["mean_waiting_time_s", "mean_travel_time_s", "co2_g_per_km",
                           "arrived", "unfinished", "teleports"]), group="group"))  # fmt: skip
    srows = sig_rows(
        d, ["ippo1h_mean", "ippo301b_mean", "dqn_s0"], ["fixed_time", "webster", "ippo301b_mean"]
    )
    srows = [
        r
        for r in srows
        if not (r["controller"] == "dqn_s0" and r["vs"] != "Fixed-time" and r["vs"] != "Webster")
    ]
    facts["ippo1h_sig"] = srows
    doc.table(Table(
        "B7_ippo1h_significance", ("1-h evaluation: paired comparisons (10 seeds)",
                                   "1 sa değerlendirme: eşleştirilmiş karşılaştırmalar (10 tohum)"),
        ("Δ = change of the mean (negative = better); * = p < 0.05; the 'vs IPPO 30-min-trained' "
         "rows answer whether retraining helped.",
         "Δ = ortalamadaki değişim (negatif = daha iyi); * = p < 0.05; 'IPPO 30 dk'ya karşı' "
         "satırları yeniden eğitimin işe yarayıp yaramadığını yanıtlar."),
        ("On toy the 1-h retraining helps a little at light and normal demand (−3 to −5 %, "
         "10/10 seeds) but is worse at peak; on OSM it is not significantly better than the "
         "30-min policy at 0.7 and 1.0 and is worse at 1.5.",
         "Toy'da 1 sa yeniden eğitimi hafif ve normal talepte biraz yardımcı oluyor (−%3 ile "
         "−%5, 10/10 tohum) ama zirvede daha kötü; OSM'de 0.7 ve 1.0'da 30 dk politikasından "
         "anlamlı biçimde iyi değil, 1.5'te daha kötü."),
        ["ai/runs/eval/*/ippo1h_final/results.csv"], srows, SIG_COLS))  # fmt: skip
    doc.figure("F06_ippo1h_waiting", F.waiting_bars(
        d, ctr, figdir / "F06_ippo1h_waiting.png",
        "Mean waiting over a 1-h horizon: 30-min-trained vs 1-h-trained IPPO"),
        ("Mean waiting time per vehicle ± 95 % CI over 1 h (3600 s), toy_corridor and "
         "osm_corridor, 10 seeds. " + PH[0],
         "1 sa (3600 sn) boyunca araç başına ortalama bekleme ± %95 GA, toy_corridor ve "
         "osm_corridor, 10 tohum. " + PH[1]))  # fmt: skip
    krows, series = kl_rows(R)
    facts["kl"] = krows
    hi = {(r["fixture"], r["Training"]): r for r in krows if r["Demand bin"] == "> 1.15"}
    lo = {(r["fixture"], r["Training"]): r for r in krows if r["Demand bin"] == "< 1.0"}
    k = ("osm_corridor", "1-h-trained")
    doc.table(
        Table(
            "B8_kl_by_demand",
            (
                "Why IPPO stops learning under high demand: PPO update size, value "
                "error and gridlock per training-demand bin",
                "IPPO neden yüksek talepte öğrenmeyi bırakıyor: eğitim talebi "
                "aralığına göre PPO güncelleme büyüklüğü, değer hatası ve kilitlenme",
            ),
            (
                "'Share KL < 1e-4' = training episodes in which the policy practically did not change; "
                "high value loss = the critic cannot predict returns; teleports = vehicles removed "
                "after being stuck.",
                "'KL < 1e-4 payı' = politikanın pratikte değişmediği eğitim bölümleri; yüksek değer "
                "kaybı = eleştirmen ödülleri tahmin edemiyor; ışınlanma = sıkışıp kaldırılan araçlar.",
            ),
            (
                f"On OSM above demand 1.15 the 1-h-trained policy barely updates in "
                f"{hi[k]['kl']:.0f} % of episodes (vs {lo[k]['kl']:.0f} % below 1.0), while value "
                f"loss and teleports explode: once the network jams, the reward signal stops "
                f"telling the policy what to do. Longer episodes make this worse, not better.",
                f"OSM'de 1.15 talebin üstünde 1 sa ile eğitilmiş politika bölümlerin %{hi[k]['kl']:.0f}"
                f"'inde neredeyse hiç güncellenmiyor (1.0'ın altında %{lo[k]['kl']:.0f}); değer kaybı ve "
                f"ışınlanma ise patlıyor: ağ kilitlenince ödül sinyali politikaya ne yapacağını "
                f"söylemiyor. Daha uzun bölümler durumu iyileştirmiyor, kötüleştiriyor.",
            ),
            ["ai/runs/ppo_ippo/*/{301b_ippo,ippo1h}_seed*/episodes.csv"],
            krows,
            [
                Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
                Col("Training", "Training"),
                Col("Demand bin", "Demand bin"),
                Col("Episodes", "Episodes"),
                Col("kl", "Share KL < 1e-4 (%)", "{:.0f}"),
                Col("vl", "Median value loss", "{:.2f}"),
                Col("tp", "Mean teleports", "{:.1f}"),
            ],
        )
    )
    doc.figure("F07_kl_vs_demand", F.kl_vs_scale(
        series, figdir / "F07_kl_vs_demand.png",
        "osm_corridor IPPO training: policy update size and gridlock vs demand"),
        ("Each dot is one IPPO training episode on osm_corridor (3 seeds pooled): approximate "
         "KL of the PPO update (left, log scale) and teleports (right) against the episode's "
         "demand scale. " + PH[0],
         "Her nokta osm_corridor'da bir IPPO eğitim bölümüdür (3 tohum birlikte): PPO "
         "güncellemesinin yaklaşık KL'si (sol, log ölçek) ve ışınlanma (sağ), bölümün talep "
         "ölçeğine karşı. " + PH[1]))  # fmt: skip


def sec_webster(doc: Doc, R: Runs, facts: dict, figdir: Path) -> None:
    doc.h(
        3,
        "4.6 Webster saturation-flow sweep (1500–1900 veh/h/lane)",
        "4.6 Webster doygunluk akımı taraması (1500–1900 araç/sa/şerit)",
    )
    sw = R.sweep
    b = R.b301b
    rows, refs, crows = [], {}, []
    for (fx, sc), s in sw.groupby(["fixture", "scale"], sort=False):
        base = b[(b.fixture == fx) & np.isclose(b.scale, sc)]
        ft = base[base.controller == "fixed_time"].set_index("seed").mean_waiting_time_s
        dq = base[base.controller == "dqn_s0"].set_index("seed").mean_waiting_time_s
        refs[(fx, sc)] = {"fixed": ft.mean(), "dqn": dq.mean()}
        best, best_m = None, np.inf
        for sf, g in s.groupby("saturation_flow"):
            gw = g.set_index("seed").mean_waiting_time_s
            from corridor_ai.reporting.data import pct, wilcoxon_p  # noqa: PLC0415

            rows.append({"fixture": fx, "scale": sc, "sf": sf, "w": gw.mean(), "wci": ci95(gw),
                         "dft": pct(ft.mean(), gw.mean()), "cyc": g.mean_cycle_s.mean(),
                         "group": f"{fx}{sc}"})  # fmt: skip
            if gw.mean() < best_m:
                best, best_m, best_s = sf, gw.mean(), gw
        p_ = wilcoxon_p(dq.loc[best_s.index], best_s)
        s1800 = s[s.saturation_flow == 1800].set_index("seed").mean_waiting_time_s
        crows.append({"fixture": fx, "scale": sc, "best": best,
                      "d1800": pct(s1800.mean(), dq.mean()),
                      "p1800": wilcoxon_p(dq.loc[s1800.index], s1800),
                      "dbest": pct(best_m, dq.mean()), "pbest": p_,
                      "wins": int((dq.loc[best_s.index] < best_s).sum())})  # fmt: skip
    facts["webster"] = crows
    doc.table(Table(
        "B9_webster_sweep", ("Webster mean waiting at five saturation-flow values (10 seeds, "
                             "30 min)", "Beş doygunluk akımı değerinde Webster ortalama bekleme "
                             "(10 tohum, 30 dk)"),
        ("Rows grouped by fixture and demand; bold = best saturation flow; 1800 is the value "
         "used in all other Webster rows.",
         "Satırlar fikstür ve talebe göre gruplu; kalın = en iyi doygunluk akımı; 1800 diğer tüm "
         "Webster satırlarında kullanılan değerdir."),
        ("The best value is at the edge of the range in 3 of 4 cases, so the sweep shows "
         "sensitivity, not a calibration. On OSM at 1.0 Webster is worse than fixed-time at "
         "every saturation flow.",
         "En iyi değer 4 durumun 3'ünde aralığın kenarında; tarama kalibrasyon değil "
         "duyarlılık gösterir. OSM 1.0'da Webster her doygunluk akımında sabit süreliden kötü."),
        ["ai/runs/eval/webster_sensitivity/results.csv", "ai/runs/eval/*/301b_final/results.csv"],
        rows,
        [Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
         Col("scale", "Demand", "{:.1f}"), Col("sf", "Saturation flow (veh/h/lane)", "{:.0f}"),
         Col("w", "Mean waiting (s/veh)", "{:.1f}", "min", ci="wci"),
         Col("dft", "Δ vs fixed-time (%)", "{:+.1f}", "min"),
         Col("cyc", "Mean cycle (s)", "{:.0f}")], group="group"))  # fmt: skip
    doc.table(Table(
        "B10_dqn_vs_webster", ("How the DQN-vs-Webster conclusion depends on the saturation flow",
                               "DQN–Webster sonucunun doygunluk akımına bağlılığı"),
        ("Δ = DQN waiting vs Webster (negative = DQN better); * = p < 0.05; 'seeds won' "
         "counts DQN wins against the best-tuned Webster.",
         "Δ = DQN beklemesi Webster'a göre (negatif = DQN daha iyi); * = p < 0.05; 'kazanılan "
         "tohum' en iyi ayarlı Webster'a karşı DQN galibiyetleri."),
        ("On toy the 301b claim 'DQN beats Webster at peak' only holds at s = 1800; against the "
         "best-tuned Webster DQN is equal (peak) or worse (normal demand). On OSM DQN beats "
         "Webster at every saturation flow.",
         "Toy'da 301b'deki 'DQN zirvede Webster'ı geçiyor' iddiası yalnız s = 1800'de geçerli; "
         "en iyi ayarlı Webster'a karşı DQN eşit (zirve) veya daha kötü (normal talep). OSM'de "
         "DQN her doygunluk akımında Webster'ı geçiyor."),
        ["ai/runs/eval/webster_sensitivity/results.csv", "ai/runs/eval/*/301b_final/results.csv"],
        crows,
        [Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
         Col("scale", "Demand", "{:.1f}"),
         Col("d1800", "DQN vs Webster s=1800: Δ (%)",
             lambda r: f"{r['d1800']:+.1f}" + ("*" if r["p1800"] < 0.05 else "")),
         Col("p1800", "p (s=1800)", lambda r: fmt_p(r["p1800"])),
         Col("best", "Best s (veh/h/lane)", "{:.0f}"),
         Col("dbest", "DQN vs best Webster: Δ (%)",
             lambda r: f"{r['dbest']:+.1f}" + ("*" if r["pbest"] < 0.05 else "")),
         Col("pbest", "p (best s)", lambda r: fmt_p(r["pbest"])),
         Col("wins", "Seeds won (waiting)", lambda r: f"{r['wins']}/10")]))  # fmt: skip
    doc.figure("F08_webster_sweep", F.webster_sweep(sw, refs, figdir / "F08_webster_sweep.png"),
               ("Webster mean waiting ± 95 % CI against saturation flow, with DQN and "
                "fixed-time (301b) as horizontal lines, for toy_corridor (1.0, 1.5) and "
                "osm_corridor (0.7, 1.0). " + PH[0],
                "Doygunluk akımına göre Webster ortalama bekleme ± %95 GA; yatay çizgiler DQN ve "
                "sabit süreli (301b); toy_corridor (1.0, 1.5) ve osm_corridor (0.7, 1.0). "
                + PH[1]))  # fmt: skip


# --------------------------------------------------------------------- C 302
EM_COLS = [
    Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
    Col("scale", "Demand", "{:.1f}"),
    Col("Controller", "Base controller"),
    Col("seeds", "Seeds"),
    Col("evs", "EVs"),
    Col("base_median_s", "EV median base (s)", "{:.0f}"),
    Col("pre_median_s", "EV median preempt (s)", "{:.0f}", "min"),
    Col("improvement_median_pct", "Improvement (median, %)", "{:.1f}", "max"),
    Col("p", "Wilcoxon p", lambda r: fmt_p(r["p"])),
    Col("meets_50", "≥ 50 %?", lambda r: yn(r["meets_50"])),
    Col("recovered_share_pct", "Recovered ≤ 180 s (%)", "{:.0f}", "max"),
    Col("censored", "Censored releases"),
    Col("non_ev_travel_delta_pct", "Non-EV travel Δ (%)", "{:+.1f}", "min"),
    Col(
        "gl",
        "Gridlocked runs base / preempt",
        lambda r: f"{r['gridlocked_base']} / {r['gridlocked_pre']}",
    ),
    Col("induced_gridlocks", "Induced gridlocks", "{}", "min"),
    Col("safety_violations", "Safety violations"),
]


def em_rows(fx: str, d: Path, label_map: dict[str, list[str]], scales=None) -> list[dict]:
    data = load_corridor(d)
    rows = []
    for sc in scales or sorted(set(data["runs"].scale)):
        for lab, mem in label_map.items():
            if not set(mem) & set(data["runs"].controller):
                continue
            r = corridor_row(data, mem, sc)
            rows.append({"fixture": fx, "scale": sc, "controller": lab, "Controller": name(lab),
                         "group": f"{fx}{sc}", "source": rel(d), **r})  # fmt: skip
    return rows


def sec_302(doc: Doc, R: Runs, facts: dict, figdir: Path) -> None:
    doc.h(2, "5. TASK-302: emergency green corridor", "5. TASK-302: acil durum yeşil koridoru")
    doc.p(
        "When an emergency vehicle (EV) approaches, the system turns its current intersection "
        "and the next two on its route green early, within the safety limits, and then hands "
        "the lights back to the normal controller. Each preemption run is compared with the "
        "same scenario (same seed, same EV departure times) without preemption. 10 EVs per "
        "1-h run, held-out seeds 1000–1009. **No-yield** = other drivers do not make way; "
        "**yield** = SUMO's 'bluelight' device (drivers make way; an EV with a free road may "
        "pass a red light).",
        "Bir acil araç (AA) yaklaştığında sistem, bulunduğu kavşağı ve güzergâhtaki sonraki iki "
        "kavşağı güvenlik sınırları içinde erkenden yeşile çevirir, sonra ışıkları normal "
        "kontrolcüye geri verir. Her öncelikli koşu, öncelik olmadan aynı senaryoyla (aynı "
        "tohum, aynı AA çıkış zamanları) karşılaştırılır. 1 sa'lik koşu başına 10 AA, görülmemiş "
        "1000–1009 tohumları. **Yol vermeyen** = diğer sürücüler yol açmaz; **yol veren** = "
        "SUMO'nun 'bluelight' aygıtı (sürücüler yol açar; yolu boş bir AA kırmızıda geçebilir).",
    )
    E = RUNS_DIR / "emergency"
    # ---- original acceptance
    doc.h(
        3,
        "5.1 Original 302 acceptance (fixed-time and the old smoke-MARL baseline)",
        "5.1 İlk 302 kabulü (sabit süreli ve eski deneme-MARL temeli)",
    )
    acc = []
    for fx in FIXTURES:
        acc += em_rows(fx, E / fx / "302_acceptance", {"fixed_time": ["fixed_time"],
                                                       "ppo": ["ppo"]})  # fmt: skip
    v1 = []
    for fx in FIXTURES:
        v1 += em_rows(
            fx,
            E / fx / "302_acceptance_v1_no_hold_budget",
            {"fixed_time": ["fixed_time"], "ppo": ["ppo"]},
        )
    for r in v1:
        r["Iteration"] = "v1: no hold budget"
    for r in acc:
        r["Iteration"] = "final: 90 s hold budget"
    facts["acc"] = acc
    ft15 = next(r for r in acc if r["fixture"] == "toy_corridor" and r["scale"] == 1.5
                and r["controller"] == "fixed_time")  # fmt: skip
    doc.table(Table(
        "C1_302_acceptance", ("302 acceptance: EV transit with and without preemption, 10 seeds "
                              "× 10 EVs (base = fixed-time or the IPPO smoke policy)",
                              "302 kabulü: öncelikli ve önceliksiz AA geçiş süresi, 10 tohum × "
                              "10 AA (temel = sabit süreli veya IPPO deneme politikası)"),
        ("Improvement = 1 − median(with) / median(without); ≥ 50 % is the task target; "
         "'induced' = gridlocks that occur only with preemption.",
         "İyileşme = 1 − medyan(öncelikli) / medyan(önceliksiz); ≥ %50 görev hedefidir; "
         "'önceliğin yol açtığı' = yalnız öncelikle oluşan kilitlenmeler."),
        (f"The ≥ 50 % target is reached only on toy at peak demand against fixed-time "
         f"({ft15['improvement_median_pct']:.1f} %). Against the learned baseline the gain is "
         f"8–16 %; on OSM 12–15 % with 2 preemption-induced gridlocks under fixed-time.",
         f"≥ %50 hedefine yalnız toy'da zirve talepte sabit süreliye karşı ulaşılıyor "
         f"(%{ft15['improvement_median_pct']:.1f}). Öğrenen temele karşı kazanç %8–16; OSM'de "
         f"%12–15 ve sabit sürelide önceliğin yol açtığı 2 kilitlenme var."),
        ["ai/runs/emergency/*/302_acceptance/{ev_trips,runs,recoveries}.csv"], acc, EM_COLS,
        group="group"))  # fmt: skip
    doc.table(Table(
        "C1b_302_hold_budget", ("Development iteration kept for transparency: first acceptance "
                                "run without the 90 s hold budget vs final",
                                "Şeffaflık için tutulan geliştirme yinelemesi: 90 sn tutma bütçesi "
                                "olmadan ilk kabul koşusu ve son hâli"),
        ("Same seeds and EVs; only the hold budget differs.",
         "Aynı tohumlar ve AA'lar; yalnız tutma bütçesi farklı."),
        ("The hold budget mainly matters on OSM with fixed-time: it reduced the "
         "preemption-induced gridlocks; elsewhere results are unchanged or nearly so.",
         "Tutma bütçesi esas olarak OSM'de sabit sürelide önemli: önceliğin yol açtığı "
         "kilitlenmeleri azalttı; diğer yerlerde sonuçlar aynı veya çok yakın."),
        ["ai/runs/emergency/*/302_acceptance_v1_no_hold_budget/", "ai/runs/emergency/*/302_acceptance/"],
        sorted(v1 + acc, key=lambda r: (r["fixture"], r["scale"], r["controller"])),
        [Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
         Col("scale", "Demand", "{:.1f}"), Col("Controller", "Base controller"),
         Col("Iteration", "Iteration"),
         Col("improvement_median_pct", "Improvement (median, %)", "{:.1f}"),
         Col("gl", "Gridlocked runs base / preempt",
             lambda r: f"{r['gridlocked_base']} / {r['gridlocked_pre']}"),
         Col("induced_gridlocks", "Induced gridlocks"),
         Col("safety_violations", "Safety violations")]))  # fmt: skip
    panels = []
    for fx, sc in (("toy_corridor", 1.0), ("toy_corridor", 1.5), ("osm_corridor", 1.0)):
        data = load_corridor(E / fx / "302_acceptance")
        groups = []
        for lab, c in (("Fixed-time", "fixed_time"), ("IPPO smoke", "ppo")):
            ev = data["ev_trips"]
            ev = ev[(ev.controller == c) & np.isclose(ev.scale, sc)]
            groups.append(
                (
                    lab,
                    ev[ev.run == "base"].duration_s.values,
                    ev[ev.run == "preempt"].duration_s.values,
                )
            )
        panels.append({"title": f"{FIX_SHORT[fx]}, demand {sc:.1f}", "groups": groups})
    doc.figure("F09_ev_acceptance", F.ev_boxes(panels, figdir / "F09_ev_acceptance.png",
                                               "302 acceptance: EV transit time per trip"),
               ("EV transit time without (grey) and with (orange) preemption, 302 acceptance, "
                "toy_corridor (1.0, 1.5) and osm_corridor (1.0); dashed line = 50 % target. "
                + PH[0],
                "302 kabulünde öncelik olmadan (gri) ve öncelikle (turuncu) AA geçiş süresi, "
                "toy_corridor (1.0, 1.5) ve osm_corridor (1.0); kesikli çizgi = %50 hedefi. "
                + PH[1]))  # fmt: skip
    # ---- rerun
    doc.h(
        3,
        "5.2 302 rerun with the 301b policies (no-yield and yield)",
        "5.2 301b politikalarıyla 302 yeniden koşusu (yol vermeyen ve yol veren)",
    )
    doc.p(
        "Base controllers: fixed-time, IPPO (3 seeds pooled) and DQN from 301b. The tables "
        "below use the spillback guard **on** (as run in the full matrix); on toy the guard "
        "never triggers, so toy rows are identical with it off (checked on 20 debug seeds, "
        "table C4). OSM with the guard off is in table C4. **IPPO rows on OSM are not valid**: "
        "the 30-min-trained IPPO baselines gridlock over 1 h (section 4.4), so preemption "
        "mostly measures un-jamming a jammed baseline.",
        "Temel kontrolcüler: 301b'den sabit süreli, IPPO (3 tohum birlikte) ve DQN. Aşağıdaki "
        "tablolarda geri taşma koruması **açık** (tam matristeki gibi); toy'da koruma hiç "
        "devreye girmiyor, bu yüzden toy satırları kapalıyken de aynı (20 hata ayıklama "
        "tohumunda kontrol edildi, tablo C4). Koruma kapalı OSM tablo C4'te. **OSM'deki IPPO "
        "satırları geçerli değil**: 30 dk ile eğitilmiş IPPO temelleri 1 saatte kilitleniyor "
        "(bölüm 4.4); öncelik çoğunlukla kilitlenmiş bir temeli açmayı ölçüyor.")  # fmt: skip
    lm = {"fixed_time": ["fixed_time"], "ippo": ["ippo_s0", "ippo_s1", "ippo_s2"],
          "dqn_s0": ["dqn_s0"]}  # fmt: skip
    rer = {}
    for var in ("noyield", "yield"):
        rows = []
        for fx in FIXTURES:
            rows += em_rows(fx, E / fx / f"302r_{var}/final", lm)
        for r in rows:
            if r["fixture"] == "osm_corridor" and r["controller"] == "ippo":
                r["Controller"] += " † not valid"
                r["_nobold"] = True
        rer[var] = rows
        vt = ("no-yield", "yol vermeyen") if var == "noyield" else ("yield", "yol veren")
        tf = {(r["fixture"], r["scale"], r["controller"]): r for r in rows}
        doc.table(Table(
            f"C2_302r_{var}", (f"302 rerun, {vt[0]} variant: EV transit per base controller "
                               "(guard on, 10 seeds × 10 EVs)",
                               f"302 yeniden koşu, {vt[1]} varyantı: temel kontrolcüye göre AA "
                               "geçişi (koruma açık, 10 tohum × 10 AA)"),
            ("Rows grouped by fixture and demand; bold = best per group; IPPO pools the 3 "
             "seeds (30 policy-seed pairs).",
             "Satırlar fikstür ve talebe göre gruplu; kalın = gruptaki en iyi; IPPO 3 tohumu "
             "birleştirir (30 politika-tohum çifti)."),
            (f"Against fixed-time on toy the corridor roughly halves EV transit "
             f"({tf[('toy_corridor', 1.0, 'fixed_time')]['improvement_median_pct']:.1f} % at "
             f"1.0, {tf[('toy_corridor', 1.5, 'fixed_time')]['improvement_median_pct']:.1f} % at "
             f"1.5) and other traffic gets faster too. Against DQN the gain is "
             f"{tf[('toy_corridor', 1.0, 'dqn_s0')]['improvement_median_pct']:.1f}–"
             f"{tf[('toy_corridor', 1.5, 'dqn_s0')]['improvement_median_pct']:.1f} % on toy and "
             f"{tf[('osm_corridor', 1.0, 'dqn_s0')]['improvement_median_pct']:.1f} % on OSM.",
             f"Toy'da sabit süreliye karşı koridor AA geçişini kabaca yarıya indiriyor (1.0'da "
             f"%{tf[('toy_corridor', 1.0, 'fixed_time')]['improvement_median_pct']:.1f}, 1.5'te "
             f"%{tf[('toy_corridor', 1.5, 'fixed_time')]['improvement_median_pct']:.1f}) ve diğer "
             f"trafik de hızlanıyor. DQN'e karşı kazanç toy'da "
             f"%{tf[('toy_corridor', 1.0, 'dqn_s0')]['improvement_median_pct']:.1f}–"
             f"{tf[('toy_corridor', 1.5, 'dqn_s0')]['improvement_median_pct']:.1f}, OSM'de "
             f"%{tf[('osm_corridor', 1.0, 'dqn_s0')]['improvement_median_pct']:.1f}."),
            [f"ai/runs/emergency/*/302r_{var}/final/{{ev_trips,runs,recoveries}}.csv"], rows,
            EM_COLS, group="group",
            note=(("OSM yield, guard on: SUMO 1.28 crashed deterministically in 2 pairs "
                   "(fixed-time seed 1005; IPPO seed 2 / seed 1008); they are excluded "
                   "(9 seeds).",
                   "OSM yol veren, koruma açık: SUMO 1.28 2 çiftte deterministik olarak çöktü "
                   "(sabit süreli tohum 1005; IPPO tohum 2 / tohum 1008); bunlar hariç (9 "
                   "tohum).") if var == "yield" else None)))  # fmt: skip
        panels = []
        for fx, sc in (("toy_corridor", 1.0), ("toy_corridor", 1.5), ("osm_corridor", 1.0)):
            ev = load_corridor(E / fx / f"302r_{var}/final")["ev_trips"]
            groups = []
            for lab, mem in (("Fixed-time", ["fixed_time"]),
                             ("IPPO" + ("†" if fx == "osm_corridor" else ""),
                              lm["ippo"]), ("DQN", ["dqn_s0"])):  # fmt: skip
                e = ev[ev.controller.isin(mem) & np.isclose(ev.scale, sc)]
                groups.append(
                    (
                        lab,
                        e[e.run == "base"].duration_s.values,
                        e[e.run == "preempt"].duration_s.values,
                    )
                )
            panels.append({"title": f"{FIX_SHORT[fx]}, demand {sc:.1f}", "groups": groups})
        fid = f"F1{0 if var == 'noyield' else 1}_ev_302r_{var}"
        doc.figure(fid, F.ev_boxes(panels, figdir / f"{fid}.png",
                                   f"302 rerun ({vt[0]}): EV transit time per trip"),
                   (f"EV transit without (grey) and with (orange) preemption, 302 rerun "
                    f"{vt[0]} variant, toy_corridor (1.0, 1.5) and osm_corridor (1.0); dashed "
                    f"= 50 % target; † OSM IPPO baselines gridlock (not valid). " + PH[0],
                    f"302 yeniden koşu {vt[1]} varyantında öncelik olmadan (gri) ve öncelikle "
                    f"(turuncu) AA geçişi, toy_corridor (1.0, 1.5) ve osm_corridor (1.0); "
                    f"kesikli = %50 hedefi; † OSM IPPO temelleri kilitleniyor (geçersiz). "
                    + PH[1]))  # fmt: skip
    facts["302r"] = rer
    # ---- guard
    doc.h(
        3,
        "5.3 Spillback (congestion) guard on vs off",
        "5.3 Geri taşma (tıkanıklık) koruması açık / kapalı",
    )
    grow = []
    for var in ("noyield", "yield"):
        for guard, d in (("on", E / "osm_corridor" / f"302r_{var}/final"),
                         ("off", E / "osm_corridor" / f"302r_{var}_guard_off/final")):  # fmt: skip
            for r in em_rows("osm_corridor", d, {"fixed_time": ["fixed_time"],
                                                 "dqn_s0": ["dqn_s0"]}):  # fmt: skip
                grow.append(r | {"Variant": "no-yield" if var == "noyield" else "yield",
                                 "Guard": guard, "Debug seeds": "held-out 1000–1009",
                                 "group": f"{var}{r['controller']}"})  # fmt: skip
    for guard, d in (("on (first debug run)", E / "osm_corridor/debug_guard_true/merged"),
                     ("on, exit rule 'none' (shipped guard)",
                      E / "osm_corridor/debug_exit_none/merged"),
                     ("on, exit rule 'lookahead'", E / "osm_corridor/debug_exit_lookahead/merged"),
                     ("off", E / "osm_corridor/debug_guard_false/merged")):  # fmt: skip
        for r in em_rows("osm_corridor", d, {"fixed_time": ["fixed_time"]}):
            grow.append(
                r
                | {
                    "Variant": "no-yield",
                    "Guard": guard,
                    "Debug seeds": "debug 2000–2019",
                    "group": "dbg_osm",
                }
            )
    for guard, d in (("on", E / "toy_corridor/debug_toy_guard_on/merged"),
                     ("off", E / "toy_corridor/debug_toy_guard_off/merged")):  # fmt: skip
        for r in em_rows("toy_corridor", d, {"fixed_time": ["fixed_time"]}):
            grow.append(r | {"Variant": "no-yield", "Guard": guard,
                             "Debug seeds": "debug 2000–2019",
                             "group": f"dbg_toy{r['scale']}"})  # fmt: skip
    facts["guard"] = grow
    doc.table(Table(
        "C4_guard_on_off", ("Spillback guard on vs off: EV improvement and preemption-induced "
                            "gridlocks", "Geri taşma koruması açık / kapalı: AA iyileşmesi ve "
                            "önceliğin yol açtığı kilitlenmeler"),
        ("Rows within a group differ only in the guard; bold = best of the group. The held-out "
         "matrix used the shipped guard (exit rule 'none').",
         "Bir gruptaki satırlar yalnız korumada farklı; kalın = grubun en iyisi. Görülmemiş "
         "tohum matrisi gönderilen korumayı (çıkış kuralı 'none') kullandı."),
        ("On the 20 debug seeds the shipped guard removed the single induced gridlock (1 → 0), "
         "but the first guard-on debug run did not (1 → 1), and on the held-out seeds the guard "
         "never helped (lower improvement, equal or more induced gridlocks). It therefore ships "
         "off; issue #4 stays open. On toy it never triggers (identical rows).",
         "20 hata ayıklama tohumunda gönderilen koruma tek kilitlenmeyi giderdi (1 → 0), ancak "
         "ilk koruma açık hata ayıklama koşusu gidermedi (1 → 1); görülmemiş tohumlarda koruma "
         "hiç yardımcı olmadı (daha düşük iyileşme, eşit veya daha çok kilitlenme). Bu yüzden "
         "kapalı geliyor; #4 açık kalıyor. Toy'da hiç devreye girmiyor (aynı satırlar)."),
        ["ai/runs/emergency/osm_corridor/302r_*{,_guard_off}/final/",
         "ai/runs/emergency/*/debug_*/merged/"], grow,
        [Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
         Col("Debug seeds", "Seeds"), Col("Variant", "Variant"), Col("scale", "Demand", "{:.1f}"),
         Col("Controller", "Base controller"), Col("Guard", "Guard"),
         Col("improvement_median_pct", "Improvement (median, %)", "{:.1f}", "max"),
         Col("induced_gridlocks", "Induced gridlocks", "{}", "min"),
         Col("recovered_share_pct", "Recovered ≤ 180 s (%)", "{:.0f}", "max"),
         Col("safety_violations", "Safety violations")], group="group"))  # fmt: skip
    # ---- ceiling
    doc.h(
        3,
        "5.4 Empty-corridor ceiling (best possible improvement)",
        "5.4 Boş koridor tavanı (mümkün olan en iyi iyileşme)",
    )
    crow = []
    for var in ("noyield", "yield"):
        for fx in FIXTURES:
            data = load_corridor(E / fx / f"302r_{var}/empty_corridor")
            r = corridor_row(data, ["fixed_time"], 0.001)
            base = {x["controller"]: x["base_median_s"] for x in rer[var]
                    if x["fixture"] == fx and x["scale"] == 1.0}  # fmt: skip
            ok_ippo = fx == "toy_corridor"
            crow.append({
                "Variant": "no-yield" if var == "noyield" else "yield", "fixture": fx,
                "empty_base": r["base_median_s"], "empty_pre": r["pre_median_s"],
                "cft": 100 * (1 - r["pre_median_s"] / base["fixed_time"]),
                "cdqn": 100 * (1 - r["pre_median_s"] / base["dqn_s0"]),
                "cippo": 100 * (1 - r["pre_median_s"] / base["ippo"]) if ok_ippo else np.nan,
                "dqn_meas": next(x["improvement_median_pct"] for x in rer[var]
                                 if x["fixture"] == fx and x["scale"] == 1.0
                                 and x["controller"] == "dqn_s0"),
            })  # fmt: skip
    facts["ceiling"] = crow
    doc.table(Table(
        "C5_empty_corridor_ceiling", ("Best possible EV improvement: EV time on a nearly empty "
                                      "network with preemption vs the real baselines at demand 1.0",
                                      "Mümkün olan en iyi AA iyileşmesi: neredeyse boş ağda "
                                      "öncelikli AA süresi ile talep 1.0'daki gerçek temeller"),
        ("Demand scale 0.001, seeds 2000–2002, 30 EVs; ceiling = 1 − (empty-network time with "
         "preemption) / (baseline median at 1.0). Even a perfect corridor cannot beat it.",
         "Talep ölçeği 0.001, tohum 2000–2002, 30 AA; tavan = 1 − (boş ağda öncelikli süre) / "
         "(1.0'daki temel medyanı). Kusursuz bir koridor bile bunu geçemez."),
        ("Against a learned controller the target of 50 % is physically out of reach on toy "
         "(ceiling about 28–31 %), because the remaining EV time is mostly driving, not waiting "
         "at red lights. With yielding drivers, the bluelight device lets an EV on a free road "
         "pass red lights, so preemption adds nothing on an empty network.",
         "Öğrenen bir kontrolcüye karşı %50 hedefi toy'da fiziksel olarak ulaşılamaz (tavan "
         "yaklaşık %28–31), çünkü kalan AA süresi çoğunlukla kırmızıda beklemek değil sürüştür. "
         "Yol veren sürücülerle bluelight aygıtı boş yoldaki AA'nın kırmızıda geçmesine izin "
         "verir; bu yüzden boş ağda önceliğin katkısı yoktur."),
        ["ai/runs/emergency/*/302r_*/empty_corridor/", "ai/runs/emergency/*/302r_*/final/"], crow,
        [Col("Variant", "Variant"), Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
         Col("empty_base", "No preemption (s)", "{:.0f}"),
         Col("empty_pre", "With preemption (s)", "{:.0f}"),
         Col("cft", "Ceiling vs fixed-time base (%)", "{:.0f}"),
         Col("cdqn", "Ceiling vs DQN base (%)", "{:.0f}"),
         Col("cippo", "Ceiling vs IPPO base (%)", "{:.0f}"),
         Col("dqn_meas", "Measured vs DQN (%)", "{:.1f}")],
        note=("OSM IPPO ceiling not shown: the IPPO baselines gridlock, so their median is not a "
              "meaningful reference.",
              "OSM IPPO tavanı gösterilmedi: IPPO temelleri kilitleniyor, medyanları anlamlı bir "
              "referans değil.")))  # fmt: skip


# --------------------------------------------------------------------- D 303
def sec_303(doc: Doc, R: Runs, facts: dict, figdir: Path, junit: Path | None) -> None:
    doc.h(
        2,
        "6. TASK-303: forecasting and LLM decision support",
        "6. TASK-303: tahmin ve LLM karar desteği",
    )
    fc = R.fc
    doc.h(
        3,
        "6.1 15-min density forecast (rolling-origin backtest)",
        "6.1 15 dk yoğunluk tahmini (kayan başlangıçlı geriye dönük test)",
    )
    doc.p(
        f"Data: 28 simulated days on toy_corridor, calibrated from real IZUM counts (day-of-week "
        f"factors, tidal peak ratio), with 22 injected lane closures; 12 arterial detectors, "
        f"5-min bins. Target: density 15 min ahead. 14 training + {fc['test_days']} test days, "
        f"an origin every 15 min ({fc['n_origins']} origins), models refitted daily on past data "
        f"only. IZUM itself has no consecutive 15-min windows, so it is used for calibration and "
        f"a day-ahead check only.",
        f"Veri: toy_corridor'da gerçek İZUM sayımlarıyla kalibre edilmiş (haftanın günü "
        f"katsayıları, gel-git zirve oranı) 28 simüle gün, 22 eklenmiş şerit kapanması; 12 arter "
        f"dedektörü, 5 dk'lık kutular. Hedef: 15 dk sonraki yoğunluk. 14 eğitim + "
        f"{fc['test_days']} test günü, her 15 dk'da bir başlangıç ({fc['n_origins']} başlangıç), "
        f"modeller her gün yalnız geçmiş veriyle yeniden eğitildi. İZUM'da ardışık 15 dk "
        f"pencereleri olmadığından yalnız kalibrasyon ve gün öncesi kontrol için kullanıldı.",
    )
    mn = {"naive": "Naive (last value)", "snaive_day": "Seasonal-naive (same time yesterday)",
          "snaive_week": "Seasonal-naive (same time last week)", "ets": "ETS (Holt-Winters)",
          "gbm": "GBM (gradient boosting)"}  # fmt: skip
    rows = []
    for scope, key in (("all", "pooled"), ("peak", "pooled_peak")):
        for m, v in fc[key].items():
            rows.append({"scope": scope, "Model": mn[m], "MAE": v["MAE"], "RMSE": v["RMSE"],
                         "MAPE (%)": v["MAPE_%"], "MASE": v["MASE"], "n": v["n"],
                         "group": scope})  # fmt: skip
    # verify pooled MAE/RMSE from the raw forecasts
    z = np.load(RUNS_DIR / "forecasting/toy_28d/backtest/forecasts.npz")
    chk = {m: float(np.mean(np.abs(z[f"pred_{m}"] - z["actual"]))) for m in fc["pooled"]}
    facts["fc_check"] = max(abs(chk[m] - fc["pooled"][m]["MAE"]) for m in chk)
    facts["fc"] = fc
    doc.table(Table(
        "D1_forecast_errors", ("15-min density forecast error by model: all test origins and "
                               "peak hours (toy_corridor, simulated detectors)",
                               "Modele göre 15 dk yoğunluk tahmin hatası: tüm test başlangıçları "
                               "ve zirve saatler (toy_corridor, simüle dedektörler)"),
        ("Errors in veh/km/lane (MAPE in %, MASE unitless); lower is better; bold = best per "
         "scope.", "Hatalar araç/km/şerit (MAPE %, MASE birimsiz); düşük iyidir; kalın = "
                   "kapsamdaki en iyi."),
        ("GBM is best on every error measure, overall and at peak, and beats all baselines on "
         "all 12 detectors (Wilcoxon p < 1e-120). At peak hours every model's error is larger, "
         "and MASE > 1 there for all of them.",
         "GBM tüm hata ölçülerinde, genelde ve zirvede en iyi ve 12 dedektörün hepsinde tüm "
         "temel yöntemleri geçiyor (Wilcoxon p < 1e-120). Zirve saatlerde her modelin hatası "
         "büyüyor ve hepsi için MASE > 1."),
        ["ai/runs/forecasting/toy_28d/backtest/metrics.json", "…/forecasts.npz"], rows,
        [Col("scope", "Scope", lambda r: "all origins" if r["scope"] == "all" else "peak 07–10, 16–20"),
         Col("Model", "Model"), Col("MAE", "MAE", "{:.2f}", "min"),
         Col("RMSE", "RMSE", "{:.2f}", "min"), Col("MAPE (%)", "MAPE (%)", "{:.1f}", "min"),
         Col("MASE", "MASE", "{:.3f}", "min")], group="group",
        note=(f"Pooled MAE re-computed from the raw forecasts for this report: max difference "
              f"{facts['fc_check']:.1e}.",
              f"Havuzlanmış MAE bu rapor için ham tahminlerden yeniden hesaplandı: en büyük fark "
              f"{facts['fc_check']:.1e}.")))  # fmt: skip
    det = fc["per_detector"]
    drows = []
    for dname in fc["detectors"]:
        r = {"Detector": dname, "group": 0}
        r |= {m: det[m][dname]["MAE"] for m in det}
        drows.append({**r, "group": dname})
    wins = fc["per_detector_wins_mae"]
    doc.table(Table(
        "D2_forecast_per_detector", ("Forecast MAE per detector (veh/km/lane) and per-detector "
                                     "wins", "Dedektör başına tahmin MAE (araç/km/şerit) ve "
                                     "dedektör bazında galibiyetler"),
        ("One row per detector (intersection : direction); bold = best model on that detector.",
         "Her satır bir dedektör (kavşak : yön); kalın = o dedektördeki en iyi model."),
        (f"GBM has the lowest MAE on {wins['naive']}/12 detectors vs naive, "
         f"{wins['snaive_day']}/12 vs seasonal-naive (day) and {wins['snaive_week']}/12 vs "
         f"seasonal-naive (week).",
         f"GBM naive'e karşı {wins['naive']}/12, mevsimsel-naive (gün) karşı "
         f"{wins['snaive_day']}/12 ve mevsimsel-naive (hafta) karşı {wins['snaive_week']}/12 "
         f"dedektörde en düşük MAE'ye sahip."),
        ["ai/runs/forecasting/toy_28d/backtest/metrics.json"], drows,
        [Col("Detector", "Detector")] + [Col(m, F.MODEL_NAMES[m], "{:.2f}", "min")
                                         for m in det], group="group"))  # fmt: skip
    iz = fc["izum"]
    doc.table(Table(
        "D3_izum_day_ahead", ("Supplementary check on real IZUM counts: day-ahead peak-window "
                              "forecast (veh/h)", "Gerçek İZUM sayımlarında ek kontrol: gün "
                              "öncesi zirve penceresi tahmini (araç/sa)"),
        (f"{len(iz['series'])} real count series, test {iz['test_period'][0]} – "
         f"{iz['test_period'][1]}, {iz['n_forecasts']} forecasts; not a 15-min forecast.",
         f"{len(iz['series'])} gerçek sayım serisi, test {iz['test_period'][0]} – "
         f"{iz['test_period'][1]}, {iz['n_forecasts']} tahmin; 15 dk tahmini değildir."),
        ("On real data GBM is also the most accurate of the three, but the margin over "
         "'same time last week' is small in MAPE.",
         "Gerçek veride de GBM üçünün en doğrusu, ancak 'geçen hafta aynı saat'e göre MAPE "
         "farkı küçük."),
        ["ai/runs/forecasting/toy_28d/backtest/metrics.json (izum)"],
        [{"Model": mn[m], "MAE": v["MAE"], "RMSE": v["RMSE"], "MAPE (%)": v["MAPE_%"]}
         for m, v in iz["pooled"].items()],
        [Col("Model", "Model"), Col("MAE", "MAE (veh/h)", "{:.0f}", "min"),
         Col("RMSE", "RMSE (veh/h)", "{:.0f}", "min"),
         Col("MAPE (%)", "MAPE (%)", "{:.1f}", "min")],
        note=("MASE not computed for IZUM (no consecutive in-sample naive scale).",
              "İZUM için MASE hesaplanmadı (ardışık örnek içi naive ölçeği yok).")))  # fmt: skip
    # example plot around an incident
    day0 = datetime.fromisoformat(json.loads((RUNS_DIR / "forecasting/toy_28d/scenario.json")
                                             .read_text("utf-8"))["start_date"])  # fmt: skip
    man = json.loads((RUNS_DIR / "forecasting/toy_28d/manifest_day15.json").read_text("utf-8"))
    inc = man["incidents"][0]
    j = fc["detectors"].index(inc["detector_id"])
    tgt = z["origins"] + 3
    t_inc0 = datetime.fromisoformat(inc["start"])
    t_inc1 = datetime.fromisoformat(inc["end"])
    times = np.array(F.to_dt(day0, tgt))
    sel = (times >= t_inc0.replace(hour=12, minute=0)) & (times <= t_inc0.replace(hour=17))
    F.forecast_example(times[sel], z["actual"][sel, j],
                       {m: z[f"pred_{m}"][sel, j] for m in ("naive", "ets", "gbm")},
                       (t_inc0, t_inc1), figdir / "F12_forecast_example.png",
                       f"{inc['detector_id']} ({man['date']})")  # fmt: skip
    doc.figure(
        "F12_forecast_example",
        figdir / "F12_forecast_example.png",
        (
            f"Actual vs forecast density 15 min ahead at detector {inc['detector_id']} on "
            f"{man['date']} (test day) around an injected lane closure "
            f"{t_inc0:%H:%M}–{t_inc1:%H:%M} (an injected lane closure on a test day). The closure "
            f"shows as a dip and a later spike; every model reacts about one step late, "
            f"which is why plain forecasts make poor alarms (Table D4). toy_corridor "
            f"simulated detectors. " + PH[0],
            f"{man['date']} (test günü) {inc['detector_id']} dedektöründe "
            f"{t_inc0:%H:%M}–{t_inc1:%H:%M} şerit kapanması çevresinde 15 dk sonraki "
            f"gerçek ve tahmini yoğunluk (bir test gününde eklenmiş şerit kapanması). Kapanma bir "
            f"düşüş ve ardından bir sıçrama olarak görünüyor; her model yaklaşık bir adım "
            f"geç tepki veriyor, düz tahminlerin zayıf alarm olmasının nedeni bu (Tablo D4). "
            f"toy_corridor simüle dedektörleri. " + PH[1],
        ),
    )
    doc.figure("F13_forecast_errors", F.forecast_errors(fc["pooled"], fc["pooled_peak"],
                                                        figdir / "F13_forecast_errors.png"),
               ("MAE and RMSE per forecast model, all test origins and peak hours, toy_corridor "
                "simulated detectors. " + PH[0],
                "Tahmin modeline göre MAE ve RMSE, tüm test başlangıçları ve zirve saatler, "
                "toy_corridor simüle dedektörleri. " + PH[1]))  # fmt: skip
    # alerts
    doc.h(
        3,
        "6.2 Bottleneck alerts (density > 40 veh/km/lane in 15 min)",
        "6.2 Darboğaz uyarıları (15 dk içinde yoğunluk > 40 araç/km/şerit)",
    )
    al = R.alerts
    arows = []
    for meth, v in al["methods"].items():
        for s in v["scores"]:
            arows.append({"Method": meth, "Alert level P ≥": s["level"], "Precision": s["precision"],
                          "Recall": s["recall"], "F1": s["F1"], "Alerts": s["alerts"],
                          "onsets": v.get("onsets", {}).get(str(s["level"])) if isinstance(
                              v.get("onsets"), dict) else None,
                          "group": s["level"]})  # fmt: skip
    md = (RUNS_DIR / "forecasting/toy_28d/alerts/summary.md").read_text("utf-8")
    for r in arows:
        for ln in md.splitlines():
            cells = [c.strip() for c in ln.strip("|").split("|")]
            if (
                len(cells) == 7
                and cells[0] == r["Method"]
                and first_float(cells[1]) == r["Alert level P ≥"]
            ):
                r["onsets"] = cells[6]
    facts["alerts"] = arows
    best = max(arows, key=lambda r: r["F1"])
    doc.table(Table(
        "D4_bottleneck_alerts", ("Bottleneck alerts: Gaussian forecast thresholds vs the "
                                 "incident-aware classifier (toy_corridor, 14 test days)",
                                 "Darboğaz uyarıları: Gauss tahmin eşikleri ile olay farkında "
                                 "sınıflandırıcı (toy_corridor, 14 test günü)"),
        (f"{al['events']} events above the threshold ({al['events_during_incidents']} during or "
         f"after an incident); bold = best per alert level; 'onsets' = jams caught before they "
         f"started.",
         f"Eşiğin üstünde {al['events']} olay ({al['events_during_incidents']}'i bir olay "
         f"sırasında veya sonrasında); kalın = uyarı düzeyindeki en iyi; 'başlangıç' = başlamadan "
         f"yakalanan sıkışmalar."),
        (f"Plain forecasts are poor alarm systems (GBM recall 0.07). Adding incident information "
         f"from cameras raises F1 to {best['F1']:.2f}, but only 1–2 of 19 jam onsets are "
         f"anticipated and there are only {al['events']} events, so these numbers are uncertain.",
         f"Düz tahminler zayıf alarm sistemleridir (GBM duyarlılığı 0.07). Kameralardan olay "
         f"bilgisi eklemek F1'i {best['F1']:.2f}'ye çıkarıyor, ancak 19 sıkışma başlangıcının "
         f"yalnız 1–2'si önceden yakalanıyor ve yalnız {al['events']} olay var; bu sayılar "
         f"belirsiz."),
        ["ai/runs/forecasting/toy_28d/alerts/alerts.json", "…/alerts/summary.md"], arows,
        [Col("Method", "Method"), Col("Alert level P ≥", "Alert level P ≥", "{:g}"),
         Col("Precision", "Precision", "{:.2f}", "max"), Col("Recall", "Recall", "{:.2f}", "max"),
         Col("F1", "F1", "{:.2f}", "max"), Col("Alerts", "Alerts"),
         Col("onsets", "Onsets anticipated")], group="group"))  # fmt: skip
    # LLM
    doc.h(3, "6.3 LLM briefings from system logs", "6.3 Sistem loglarından LLM brifingleri")
    doc.p(
        "20 synthetic 1.5-h SUMO scenarios with 32 injected incidents (accidents, lane closures), "
        "17 EVs handled by 302 preemption, queue episodes and 5 sensor faults; a ground-truth "
        "manifest records what was injected. Pipeline: logs → numbered fact sheet → local LLM "
        "(temperature 0, JSON) → grounding validator → one retry → template fallback. "
        "synthetic_v2 adds 66 forecast alerts from the incident-aware classifier.",
        "20 sentetik 1.5 sa'lik SUMO senaryosu: 32 eklenmiş olay (kaza, şerit kapanması), 302 "
        "önceliğiyle geçen 17 AA, kuyruk dönemleri ve 5 sensör arızası; neyin eklendiğini bir "
        "doğruluk manifestosu kaydeder. Akış: loglar → numaralı olgu listesi → yerel LLM "
        "(sıcaklık 0, JSON) → dayanak doğrulayıcı → bir yeniden deneme → şablona düşme. "
        "synthetic_v2 olay farkında sınıflandırıcıdan 66 tahmin uyarısı ekler.")  # fmt: skip
    lrows, chart = [], []
    for logs, ev, lab in (
        ("synthetic_v1", "eval_template", "template (no model)"),
        ("synthetic_v1", "eval_ollama_qwen3_4b-instruct", "qwen3:4b-instruct"),
        ("synthetic_v1", "eval_ollama_qwen3_8b", "qwen3:8b"),
        ("synthetic_v2", "eval_template", "template (no model)"),
        ("synthetic_v2", "eval_ollama_qwen3_4b-instruct", "qwen3:4b-instruct"),
    ):
        m = llm_metrics(logs, ev)
        if not m:
            continue
        s = m["summary"]
        lat = [x["latency_s"] for x in m["per_scenario"]]
        fa = s.get("forecast_alerts")
        first = (
            sum(x["first_attempt_ok"] for x in m["per_scenario"])
            if s["provider"] != "template"
            else None
        )
        lrows.append({
            "Log set": logs, "Provider": lab, "inc": s["incidents_reported"], "inc_n": s["incidents"],
            "ev": s["evs_reported"], "ev_n": s["evs"], "sf": s["sensor_faults_reported"],
            "sf_n": s["sensor_faults"], "fa": s.get("forecast_alerts_reported"), "fa_n": fa,
            "False incident alerts": s["false_incident_alerts"],
            "Ungrounded items": s["final_ungrounded"], "first": first,
            "Retries": s["retries"], "Fallbacks": s["fallbacks"],
            "mean_s": float(np.mean(lat)), "median_s": float(np.median(lat)),
            "accepted": s["accepted"], "inc_r": s["incident_recall"], "ev_r": s["ev_recall"],
            "group": logs,
        })  # fmt: skip
        chart.append({"label": f"{lab.split(' ')[0]} ({logs[-2:]})", "incident": s["incident_recall"],
                      "ev": s["ev_recall"], "sensor": s["sensor_fault_recall"],
                      "forecast": s.get("forecast_alert_recall", np.nan),
                      "first_pass": (first / 20) if first is not None else np.nan,
                      "mean_s": float(np.mean(lat))})  # fmt: skip
    facts["llm"] = lrows
    q = next(
        r for r in lrows if r["Provider"] == "qwen3:4b-instruct" and r["Log set"] == "synthetic_v1"
    )
    doc.table(Table(
        "D5_llm_comparison", ("LLM briefings: template vs qwen3:4b-instruct vs qwen3:8b on 20 "
                              "synthetic scenarios", "LLM brifingleri: 20 sentetik senaryoda "
                              "şablon, qwen3:4b-instruct ve qwen3:8b"),
        ("Counts are 'reported / injected'; 'ungrounded' = claims in the final briefing not "
         "backed by a fact; acceptance = recall ≥ 0.9 and 0 ungrounded; bold = best per log set.",
         "Sayılar 'bildirilen / eklenen'; 'dayanaksız' = son brifingde bir olguya dayanmayan "
         "iddialar; kabul = duyarlılık ≥ 0.9 ve 0 dayanaksız; kalın = log setindeki en iyi."),
        (f"The default local model qwen3:4b-instruct reported all {q['inc_n']} incidents with 0 "
         f"ungrounded claims and passed the validator on the first try in {q['first']}/20 "
         f"scenarios; the larger qwen3:8b was slower and missed more. The template (no model) is "
         f"the reference: complete but not natural language.",
         f"Varsayılan yerel model qwen3:4b-instruct {q['inc_n']} olayın hepsini 0 dayanaksız "
         f"iddiayla bildirdi ve doğrulayıcıyı {q['first']}/20 senaryoda ilk denemede geçti; daha "
         f"büyük qwen3:8b daha yavaş ve daha çok kaçırdı. Şablon (modelsiz) referanstır: eksiksiz "
         f"ama doğal dil değil."),
        ["ai/runs/decision_support/synthetic_v{1,2}/eval_*/metrics.json"], lrows,
        [Col("Log set", "Log set"), Col("Provider", "Provider"),
         Col("inc_r", "Incident recall", lambda r: f"{r['inc']}/{r['inc_n']}"),
         Col("ev_r", "EV recall", lambda r: f"{r['ev']}/{r['ev_n']}"),
         Col("sf", "Sensor faults", lambda r: f"{r['sf']}/{r['sf_n']}"),
         Col("fa", "Forecast alerts", lambda r: "–" if r["fa_n"] is None
             else f"{r['fa']}/{r['fa_n']}"),
         Col("False incident alerts", "False incident alerts"),
         Col("Ungrounded items", "Ungrounded items"),
         Col("first", "First attempt passes", lambda r: "–" if r["first"] is None
             else f"{r['first']}/20"),
         Col("Retries", "Retries"), Col("Fallbacks", "Fallbacks"),
         Col("mean_s", "Mean s / briefing", "{:.1f}"),
         Col("median_s", "Median s / briefing", "{:.1f}"),
         Col("accepted", "Accepted", lambda r: yn(r["accepted"]))]))  # fmt: skip
    doc.figure("F14_llm", F.llm_chart(chart, figdir / "F14_llm.png"),
               ("Recall per item type, first-attempt pass rate and mean time per briefing for "
                "the template and two local LLMs (v1 = synthetic_v1, v2 = with forecast alerts); "
                "synthetic logs from the toy_corridor placeholder fixture, not real system logs.",
                "Şablon ve iki yerel LLM için öğe türüne göre duyarlılık, ilk deneme geçme oranı "
                "ve brifing başına ortalama süre (v1 = synthetic_v1, v2 = tahmin uyarılı); "
                "toy_corridor yer tutucu fikstüründen sentetik loglar, gerçek sistem logları "
                "değil."))  # fmt: skip
    # adversarial
    cases = [
        ("bornova", "Invented place: 'Traffic also backed up in Bornova [F1]'"),
        ("invented_road", "Invented road: 'Ataturk Boulevard was jammed'"),
        ("wrong_time", "Wrong time: 'It began at 07:50'"),
        ("uncited_number", "Number not in the cited fact: 'About 45 vehicles'"),
        ("unknown_fact", "Citation of a fact that does not exist: [F99]"),
        ("wrong_intersection_field", "Alert placed at an intersection its facts do not name"),
        ("invented_intersection_id", "Non-pilot intersection id 'bornova_square'"),
        ("wrong_time_range", "Alert time range outside the cited facts"),
        ("accident_vs_closure", "Lane closure described as a crash (accident)"),
        ("injuries", "Invented injuries: 'Two people were injured'"),
        ("fire", "Invented fire: 'A fire was reported'"),
        ("place_not_in_cited_fact", "Place named that the cited fact does not contain"),
        ("wrong_date", "Wrong date: 'On 2026-03-15'"),
        (
            "forecast_alert_fact_template_and_grounding",
            "Prediction word ('predicted to jam') without a cited forecast fact",
        ),
    ]
    status = tests_history.junit_cases(junit) if junit and junit.exists() else {}
    adv = []
    for cid, desc in cases:
        key = next((k for k in status if cid in k), None)
        st = status.get(key) if key else None
        adv.append(
            {
                "Test case": cid,
                "Injected error": desc,
                "Rejected?": (
                    "rejected"
                    if st == "passed"
                    else ("not measured" if st is None else "accepted (test failed)")
                ),
            }
        )
    facts["adv"] = adv
    doc.table(Table(
        "D6_adversarial_tests", ("Adversarial grounding tests: is a wrong briefing rejected?",
                                 "Çekişmeli dayanak testleri: hatalı bir brifing reddediliyor mu?"),
        ("Each row injects one error into an otherwise valid briefing; 'rejected' = the "
         "validator caught it (unit test passed in this run).",
         "Her satır geçerli bir brifinge tek bir hata ekler; 'reddedildi' = doğrulayıcı yakaladı "
         "(birim testi bu koşuda geçti)."),
        (f"Injected errors rejected: {_adv_count(adv)}. Known limit: the validator is lexical, so a number written as a word "
         "('two') or an off-rule severity can still pass.",
         f"Reddedilen eklenmiş hatalar: {_adv_count(adv)}. Bilinen sınır: doğrulayıcı sözcük tabanlı; yazıyla yazılmış bir sayı "
         "('iki') veya kurala aykırı bir önem derecesi yine de geçebilir."),
        ["ai/tests/unit/test_decision_support.py"], adv,
        [Col("Test case", "Test case"), Col("Injected error", "Injected error"),
         Col("Rejected?", "Rejected?")]))  # fmt: skip


# ---------------------------------------------------------------- scorecard
def _adv_count(adv: list[dict]) -> str:
    if all(a["Rejected?"] == "not measured" for a in adv):
        return "not measured (tests skipped)"
    return f"{sum(a['Rejected?'] == 'rejected' for a in adv)}/{len(adv)}"


def scorecard(R: Runs, facts: dict) -> list[dict]:
    S = []
    b = R.b301b
    n_train = len(R.train_runs) + len(R.v1_train)
    tot_runs = sum(f["Runs"] for f in facts["safety"])
    viol = sum(f["Safety violations"] for f in facts["safety"])
    drift = sum(f["Drift (mismatches)"] for f in facts["safety"])
    S.append({"Task": "301", "Criterion": "MARL state/action/reward modelled and trained in "
              "PyTorch", "Target": "working training on the corridor",
              "Measured result": f"{n_train} training runs (IPPO and DQN), three networks; every run "
              f"ends better than its first evaluation (Tables B4, V5)", "Condition": "toy + OSM placeholders",
              "Status": "✅ met", "Explanation": "Policies train and beat fixed-time in "
              "most conditions."})  # fmt: skip
    S.append({"Task": "301", "Criterion": "Loss and cumulative-reward curves documented in "
              "TensorBoard", "Target": "plots exist", "Measured result":
              f"TensorBoard logs for all {n_train} runs; Figures F03–F05, F16",
              "Condition": "–", "Status": "✅ met", "Explanation": "Curves reproduced in this "
              "report from the TensorBoard files."})  # fmt: skip

    def d(fx, sc, c, base="fixed_time", m="mean_waiting_time_s"):
        s = b[(b.fixture == fx) & np.isclose(b.scale, sc)]
        return compare(s, c, base, m)

    t = d("toy_corridor", 1.0, "dqn_s0")
    o = d("osm_corridor", 1.0, "dqn_s0")
    ow = d("osm_corridor", 1.0, "dqn_s0", "webster")
    S.append({"Task": "301", "Criterion": "KPI intersection waiting 85 → 55 s", "Target":
              "−35 % vs fixed-time", "Measured result": f"DQN: toy {t['delta_pct']:+.0f} %, OSM "
              f"{o['delta_pct']:+.0f} % (p = {fmt_p(o['p'])}); vs Webster on OSM "
              f"{ow['delta_pct']:+.0f} %", "Condition": "demand 1.0, 10 seeds, 30 min",
              "Status": "🟡 partially met", "Explanation": "Met on toy (but its fixed-time plan is "
              "untuned); on the more realistic OSM layout −15 %, short of −35 %."})  # fmt: skip
    t = d("toy_corridor", 1.5, "dqn_s0", m="mean_travel_time_s")
    o = d("osm_corridor", 1.5, "dqn_s0", m="mean_travel_time_s")
    S.append(
        {
            "Task": "301",
            "Criterion": "KPI peak travel time 24.5 → 17.0 min",
            "Target": "−31 % vs fixed-time at peak",
            "Measured result": f"DQN at peak: toy "
            f"{t['delta_pct']:+.0f} %, OSM {o['delta_pct']:+.0f} % ({sig(o['p'])})",
            "Condition": "demand 1.5, 10 seeds",
            "Status": "🟡 partially met",
            "Explanation": "Met on toy; on OSM the peak is oversaturated for every controller.",
        }
    )
    t = d("toy_corridor", 1.0, "dqn_s0", m="co2_g_per_km")
    o = d("osm_corridor", 1.0, "dqn_s0", m="co2_g_per_km")
    S.append({"Task": "301", "Criterion": "KPI CO₂ 185 → 148 g/km", "Target": "−20 % vs "
              "fixed-time", "Measured result": f"DQN: toy {t['delta_pct']:+.0f} %, OSM "
              f"{o['delta_pct']:+.1f} %", "Condition": "demand 1.0, 10 seeds",
              "Status": "🟡 partially met", "Explanation": "Large cut on toy, about zero on OSM "
              "(fewer stops are offset by other driving)."})  # fmt: skip
    if facts.get("ippo1h_rows"):
        g = {(r["fixture"], r["scale"], r["controller"]): r["mean_waiting_time_s"]
             for r in facts["ippo1h_rows"]}  # fmt: skip
        k = next(r for r in facts["ippo1h_sig"] if r["fixture"] == "osm_corridor"
                 and r["scale"] == 1.0 and r["controller"] == "ippo1h_mean"
                 and r["vs"] == "Fixed-time")  # fmt: skip
        S.append({"Task": "301", "Criterion": "Open item: IPPO holds up over a 1-h horizon",
                  "Target": "no worse than fixed-time over 1 h", "Measured result":
                  f"OSM 1.0: IPPO 1-h-trained {g[('osm_corridor', 1.0, 'ippo1h_mean')]:.0f} s vs "
                  f"fixed-time {g[('osm_corridor', 1.0, 'fixed_time')]:.0f} s ({k['dw']:+.0f} %, "
                  f"{k['ww']}/10 seeds); DQN {g[('osm_corridor', 1.0, 'dqn_s0')]:.0f} s",
                  "Condition": "1-h horizon, 10 seeds", "Status": "❌ not met",
                  "Explanation": "Retraining on 1-h episodes did not fix IPPO; DQN stays the "
                  "main learned controller."})  # fmt: skip
    S.append(
        {
            "Task": "301/302",
            "Criterion": "Signal safety limits, no conflicting greens",
            "Target": "0 violations",
            "Measured result": f"{viol} violations, {drift} drift in "
            f"{tot_runs:,} runs/episodes",
            "Condition": "all families (Table A2)",
            "Status": "✅ met" if viol == 0 and drift == 0 else "❌ not met",
            "Explanation": "Independent monitor; hardware interlock remains authoritative.",
        }
    )
    rer = facts["302r"]
    f = {(v, r["fixture"], r["scale"], r["controller"]): r for v in rer for r in rer[v]}
    a = f[("noyield", "toy_corridor", 1.5, "fixed_time")]
    a2 = f[("noyield", "toy_corridor", 1.0, "fixed_time")]
    dq = max(f[(v, "toy_corridor", s, "dqn_s0")]["improvement_median_pct"]
             for v in rer for s in (1.0, 1.5))  # fmt: skip
    od = f[("noyield", "osm_corridor", 1.0, "dqn_s0")]
    S.append({"Task": "302", "Criterion": "EV transit ≥ 50 % shorter than baseline on the 3 km "
              "corridor", "Target": "≥ 50 %", "Measured result": f"vs fixed-time: toy "
              f"{a['improvement_median_pct']:.1f} % (peak), {a2['improvement_median_pct']:.1f} % "
              f"(normal); vs DQN ≤ {dq:.1f} %; OSM vs DQN {od['improvement_median_pct']:.1f} %",
              "Condition": "10 seeds × 10 EVs, 1 h", "Status": "🟡 partially met",
              "Explanation": "Met only against today's fixed-time at peak on toy; against a "
              "learned controller the physical ceiling is about 28–31 %."})  # fmt: skip
    S.append({"Task": "302", "Criterion": "KPI EV transit 12.0 → 4.5 min over 3 km", "Target":
              "−62.5 %", "Measured result": f"best valid: {max(r['improvement_median_pct'] for v in rer for r in rer[v] if r['controller'] == 'fixed_time'):.1f} %",
              "Condition": "toy, fixed-time base", "Status": "❌ not met",
              "Explanation": "Even the best case is about 53 %; absolute minutes are not "
              "comparable on placeholder networks."})  # fmt: skip
    rec_l = [
        r["recovered_share_pct"]
        for v in rer
        for r in rer[v]
        if r["fixture"] == "toy_corridor" and r["controller"] in ("dqn_s0", "ippo")
    ]
    ind = sum(r["induced_gridlocks"] for v in rer for r in rer[v] if r["controller"] == "fixed_time"
              and r["fixture"] == "osm_corridor")  # fmt: skip
    ind_off = sum(
        r["induced_gridlocks"]
        for r in facts["guard"]
        if r["Guard"] == "off"
        and r["controller"] == "fixed_time"
        and r["Debug seeds"].startswith("held")
    )
    rec_o = [
        r["recovered_share_pct"]
        for v in rer
        for r in rer[v]
        if r["fixture"] == "osm_corridor" and r["controller"] in ("dqn_s0", "fixed_time")
    ]
    S.append({"Task": "302", "Criterion": "Safe, smooth hand-back to MARL after the EV",
              "Target": "0 violations; queues recover", "Measured result":
              f"0 violations; recovered ≤ 180 s: {min(rec_l):.0f}–{max(rec_l):.0f} % (toy, "
              f"learned base), {min(rec_o):.0f}–{max(rec_o):.0f} % (OSM, fixed-time and DQN base); {ind} preemption-induced gridlocks with the guard on, {ind_off} with it off (OSM, "
              f"fixed-time base)",
              "Condition": "302 rerun", "Status": "🟡 partially met",
              "Explanation": "Hand-back is safe; on OSM preemption can trigger gridlock (issue "
              "#4 open)."})  # fmt: skip
    fc = facts["fc"]
    S.append({"Task": "303", "Criterion": "15-min density forecast validated", "Target":
              "beat naive and seasonal-naive", "Measured result":
              f"GBM MAE {fc['pooled']['gbm']['MAE']:.2f} vs naive {fc['pooled']['naive']['MAE']:.2f} "
              f"veh/km/lane; best on 12/12 detectors", "Condition": "28 simulated days, IZUM-"
              "calibrated", "Status": "✅ met", "Explanation": "Also best on real IZUM day-ahead "
              "counts (MAPE 14.4 %)."})  # fmt: skip
    al = max(facts["alerts"], key=lambda r: r["F1"])
    S.append({"Task": "303", "Criterion": "Predict bottlenecks in advance", "Target":
              "useful alerts", "Measured result": f"best F1 {al['F1']:.2f} (precision "
              f"{al['Precision']:.2f}, recall {al['Recall']:.2f})", "Condition": "54 events, "
              "toy", "Status": "🟡 partially met", "Explanation": "Works for lane closures; "
              "onsets rarely caught; accident-aware alerts open."})  # fmt: skip
    q = next(r for r in facts["llm"] if r["Provider"] == "qwen3:4b-instruct"
             and r["Log set"] == "synthetic_v1")  # fmt: skip
    S.append({"Task": "303", "Criterion": "LLM produces anomaly and accident summaries from "
              "logs", "Target": "recall ≥ 0.9, 0 ungrounded", "Measured result":
              f"qwen3:4b-instruct: incidents {q['inc']}/{q['inc_n']}, EVs {q['ev']}/{q['ev_n']}, "
              f"0 ungrounded; adversarial errors rejected: {_adv_count(facts['adv'])}", "Condition": "20 synthetic "
              "scenarios", "Status": "✅ met", "Explanation": "On synthetic logs; real system logs "
              "not available yet."})  # fmt: skip
    S.append(
        {
            "Task": "all",
            "Criterion": "Validation on the real digital twin",
            "Target": "real network + calibrated demand",
            "Measured result": "not measured",
            "Condition": "–",
            "Status": "⏳ not yet measurable",
            "Explanation": "Network, TLS ids "
            "and O/D from the simulation module are pending; onboarding kit is ready.",
        }
    )
    S.append({"Task": "–", "Criterion": "KPI edge inference < 85 ms, fail-safe < 35 ms",
              "Target": "< 85 ms / < 35 ms", "Measured result": "not measured",
              "Condition": "–", "Status": "⏳ not yet measurable", "Explanation": "Belongs to the "
              "edge and hardware modules, not the AI module."})  # fmt: skip
    v1_scorecard(S, R, facts)
    v1b.update_scorecard(S, facts)
    return S


SC_TR = {  # Turkish explanations for the scorecard, keyed by criterion prefix
    "MARL state": (
        "PyTorch'ta MARL durum/aksiyon/ödül modeli ve eğitim",
        "Politikalar kararlı eğitiliyor ve çoğu koşulda sabit süreliyi geçiyor.",
    ),
    "Loss and": (
        "Kayıp ve kümülatif ödül eğrileri TensorBoard'da",
        "Eğriler bu raporda TensorBoard dosyalarından yeniden üretildi.",
    ),
    "KPI intersection": (
        "KPI kavşak bekleme 85 → 55 sn",
        "v1 ve toy'da sayıya ulaşılıyor, ama ikisinin de sabit süreli planı ayarsız; "
        "doğrulamak için gerçek planlar gerekli.",
    ),
    "KPI peak": (
        "KPI zirve yolculuk süresi 24.5 → 17.0 dk",
        "Toy'da karşılandı; v1'de belirgin ama daha küçük bir kazanç.",
    ),
    "KPI CO₂": (
        "KPI CO₂ 185 → 148 g/km",
        "Toy'da büyük, v1'de küçük bir düşüş.",
    ),
    "Open item: IPPO": (
        "Açık madde: IPPO 1 saatlik ufukta dayanıyor mu",
        "v1'de dayanıyor, eski ağda başarısızdı. Algoritma aynı; kilitlenen bir "
        "ağda yine başarısız olabilir.",
    ),
    "Signal safety": (
        "Sinyal güvenlik sınırları, çakışan yeşil yok",
        "Bağımsız izleyici; donanım kilidi yetkili olmaya devam ediyor.",
    ),
    "EV transit ≥": (
        "3 km koridorda AA geçişi temele göre ≥ %50 kısa",
        "Yalnız bugünkü sabit süreliye karşı toy'da zirvede karşılandı; öğrenen "
        "kontrolcüye karşı fiziksel tavan yaklaşık %28–31.",
    ),
    "KPI EV": (
        "KPI AA geçişi 3 km'de 12.0 → 4.5 dk",
        "En iyi durum bile yaklaşık %53; mutlak dakikalar yer tutucu ağlarda " "karşılaştırılamaz.",
    ),
    "Safe, smooth": (
        "AA geçtikten sonra MARL'a güvenli ve sarsıntısız dönüş",
        "Dönüş güvenli; OSM'de öncelik kilitlenmeyi tetikleyebiliyor (#4 açık).",
    ),
    "15-min density": (
        "15 dk yoğunluk tahmini doğrulandı",
        "Gerçek İZUM gün öncesi sayımlarında da en iyi (MAPE %14.4).",
    ),
    "Predict bottlenecks": (
        "Darboğazları önceden tahmin etme",
        "Şerit kapanmalarında çalışıyor; başlangıçlar nadiren yakalanıyor; "
        "kaza farkında uyarılar açık.",
    ),
    "LLM produces": (
        "LLM loglardan anomali ve kaza özetleri üretiyor",
        "Sentetik loglarda; gerçek sistem logları henüz yok.",
    ),
    "Validation on": (
        "Gerçek dijital ikizde doğrulama",
        "Simülasyon modülünden ağ, TLS kimlikleri ve O/D bekleniyor; uyum kiti " "hazır.",
    ),
    "KPI edge": (
        "KPI uç çıkarım < 85 ms, arıza emniyeti < 35 ms",
        "Uç ve donanım modüllerine ait, yapay zekâ modülüne değil.",
    ),
}


def add_scorecard(doc: Doc, S: list[dict]) -> None:
    for r in S:
        tr = next((v for k, v in SC_TR.items() if r["Criterion"].startswith(k)), None)
        r["Criterion_tr"], r["Explanation_tr"] = tr if tr else (r["Criterion"], r["Explanation"])
    doc.table(Table(
        "T00_scorecard", ("Scorecard: every acceptance criterion and proposal KPI",
                          "Karne: her kabul kriteri ve öneri KPI'ı"),
        ("One row per criterion; KPI targets are converted to relative changes because the "
         "placeholder networks do not reproduce the absolute baseline values (e.g. 24.5 min).",
         "Her satır bir kriter; yer tutucu ağlar mutlak temel değerleri (ör. 24.5 dk) "
         "üretmediği için KPI hedefleri göreli değişime çevrildi."),
        ("Safety, training, forecasting and the LLM meet their criteria; the waiting KPI "
         "is reached on toy and v1, against untuned fixed-time plans; the emergency corridor meets ≥ 50 % only against fixed-time at "
         "peak; nothing is validated on the real twin yet.",
         "Güvenlik, eğitim, tahmin ve LLM kriterlerini karşılıyor; bekleme KPI'ına "
         "toy ve v1'de, ayarsız sabit süreli planlara karşı ulaşılıyor; acil koridor ≥ %50'yi yalnız zirvede sabit süreliye karşı "
         "karşılıyor; gerçek ikizde henüz hiçbir şey doğrulanmadı."),
        ["sections 3–6 of this report", "ai/docs/tasks_tr.md", "README.md (KPI targets)"], S,
        [Col("Task", "Task"), Col("Criterion", "Criterion"), Col("Target", "Target"),
         Col("Measured result", "Measured result"), Col("Condition", "Condition"),
         Col("Status", "Status"), Col("Explanation", "Explanation")]))  # fmt: skip


# ---------------------------------------------------------------- consistency
def inconsistencies(R: Runs, facts: dict) -> list[dict]:
    rows = []
    E = RUNS_DIR / "emergency"
    mat = sum(len(load_corridor(d)["runs"]) for d in E.glob("*/302r_*yield/final"))
    goff = sum(len(load_corridor(d)["runs"]) for d in E.glob("osm_corridor/302r_*_guard_off/final"))
    rows.append(
        {
            "Where": "README (302 rerun), PR #8",
            "Stated": "0 violations in 678 runs " "(598 matrix + 80 guard-off)",
            "Raw data": f"runs.csv: {mat} matrix + {goff} "
            f"guard-off = {mat + goff} runs (all 0 violations)",
            "Resolution": "use raw count; the conclusion (0 violations) is unchanged",
        }
    )
    acc = sum(len(load_corridor(d)["runs"]) for d in E.glob("*/302_acceptance"))
    v1 = sum(len(load_corridor(d)["runs"]) for d in E.glob("*/302_acceptance_v1_no_hold_budget"))
    rows.append(
        {
            "Where": "PR #3, README (302)",
            "Stated": "acceptance = 240 runs",
            "Raw data": f"302_acceptance: {acc} runs; first run without hold budget: {v1}",
            "Resolution": "240 = both iterations; reported separately in A2",
        }
    )
    rows.append(
        {
            "Where": "PR #3, README (302)",
            "Stated": "physical ceiling ≈ 26 % (empty " "corridor 178 s vs MARL baseline 241 s)",
            "Raw data": "empty-corridor run "
            "(302r): preempt median 173 s, mean 178 s; 178 is a mean, 241 a median",
            "Resolution": "use 302r medians (Table C5: 31 % no-yield vs DQN)",
        }
    )
    rows.append(
        {
            "Where": "PR #3",
            "Stated": "OSM corridor 2.97 km",
            "Raw data": "corridor.yaml after PR #13: 3.18 km (edge missing from the old sum)",
            "Resolution": "use 3.18 km; EV times unaffected (tripinfo)",
        }
    )
    rows.append(
        {
            "Where": "README tests table",
            "Stated": "145 unit + 24 SUMO",
            "Raw data": (
                f"{facts['history'][-1]['unit']} unit + "
                f"{facts['history'][-1]['sumo']} SUMO on develop"
                if facts.get("history")
                else "not measured"
            ),
            "Resolution": "README table is stale; use A3/A4",
        }
    )
    rows.append({"Where": "PRs #12, #14, #15", "Stated": "147 / 150 / 147 unit tests",
                 "Raw data": "155–159 at their merge commits", "Resolution": "PRs counted their "
                 "branch before sibling PRs merged; use A3"})  # fmt: skip
    rows.append(
        {
            "Where": "README (302 rerun) table header",
            "Stated": "'Spillback guard: off' for " "all rows",
            "Raw data": "toy rows come from guard-on runs (302r_*/final); "
            "identical to guard-off on toy (debug seeds)",
            "Resolution": "state the guard per table (C2, C4)",
        }
    )
    rows.append(
        {
            "Where": "302 summary.md (all)",
            "Stated": "non-EV Δ computed from unrounded " "values",
            "Raw data": "runs.csv stores non-EV times rounded to 0.1 s; "
            "recomputed Δ differs by ≤ 0.2 pp",
            "Resolution": "report raw-CSV values",
        }
    )
    rows.append(
        {
            "Where": "README (302 rerun), PR #8",
            "Stated": "guard reduced the induced " "gridlocks on the 20 debug seeds from 1 to 0",
            "Raw data": "true for the shipped "
            "guard (debug_exit_none: 0 induced) but not for the first guard-on debug run "
            "(debug_guard_true: 1 induced, same summary config text)",
            "Resolution": "both shown in Table C4; conclusion (guard ships off) unchanged",
        }
    )
    rows.append(
        {
            "Where": "Request: 'IPPO 1-hour PR'",
            "Stated": "PR exists",
            "Raw data": "no PR found (gh pr list); results only in ai/runs/eval/*/ippo1h_final",
            "Resolution": "results reported here from raw outputs",
        }
    )
    rows.append(
        {
            "Where": "ai/runs/*.csv readers",
            "Stated": "–",
            "Raw data": "OSM TLS ids "
            "contain '#', so pandas comment='#' truncates rows (found while building this "
            "report)",
            "Resolution": "report reader skips only the first comment line",
        }
    )
    return rows


# ------------------------------------------------------------------ appendix
def sec_appendix(doc: Doc, R: Runs) -> None:
    doc.h(2, "Appendix: per-seed tables", "Ek: tohum bazında tablolar")
    for tid, df, title, src in (
        (
            "P1_301b_per_seed",
            R.b301b,
            (
                "301b mean waiting (s/veh) per seed, every policy",
                "301b tohum bazında ortalama bekleme (sn/araç), her " "politika",
            ),
            "ai/runs/eval/*/301b_final/results.csv",
        ),
        (
            "P2_ippo1h_per_seed",
            R.ippo1h,
            (
                "1-h evaluation mean waiting (s/veh) per seed, every " "policy",
                "1 sa değerlendirme tohum bazında ortalama " "bekleme (sn/araç), her politika",
            ),
            "ai/runs/eval/*/ippo1h_final/results.csv",
        ),
        (
            "P3_horizon3600_per_seed",
            R.h3600,
            (
                "1-h diagnostic (301b policies, OSM 1.0) mean " "waiting per seed",
                "1 sa tanılama (301b " "politikaları, OSM 1.0) tohum bazında bekleme",
            ),
            "ai/runs/eval/osm_corridor/301b_horizon3600/*/results.csv",
        ),
    ):
        if df.empty:
            continue
        ctrls = sorted(set(df.controller) - {"actuated"}, key=order_key)
        rows = []
        for (fx, sc, seed), g in df.groupby(["fixture", "scale", "seed"]):
            r = {"fixture": fx, "scale": sc, "Seed": seed, "group": f"{fx}{sc}{seed}"}
            r |= {c: float(g[g.controller == c].mean_waiting_time_s.iloc[0])
                  for c in ctrls if c in set(g.controller)}  # fmt: skip
            rows.append(r)
        doc.table(Table(
            tid, title,
            ("One row per fixture, demand and seed; bold = lowest waiting in that row.",
             "Her satır bir fikstür, talep ve tohum; kalın = o satırdaki en düşük bekleme."),
            ("Shows how consistent the ranking is across seeds.",
             "Sıralamanın tohumlar arasında ne kadar tutarlı olduğunu gösterir."),
            [src], rows,
            [Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
             Col("scale", "Demand", "{:.1f}"), Col("Seed", "Seed")]
            + [Col(c, name(c), "{:.1f}", "min") for c in ctrls], group="group"))  # fmt: skip
    E = RUNS_DIR / "emergency"
    rows = []
    for var in ("noyield", "yield"):
        for fx in FIXTURES:
            data = load_corridor(E / fx / f"302r_{var}/final")
            ev = data["ev_trips"]
            g = ev.groupby(["controller", "scale", "seed", "run"]).duration_s.mean().unstack("run")
            for (c, sc, seed), r in g.iterrows():
                rows.append({"Variant": "no-yield" if var == "noyield" else "yield",
                             "fixture": fx, "scale": sc, "Controller": name(c), "Seed": seed,
                             "base": r.get("base"), "pre": r.get("preempt"),
                             "imp": 100 * (1 - r.get("preempt") / r.get("base"))})  # fmt: skip
    doc.table(Table(
        "P4_302r_per_seed", ("302 rerun: mean EV transit per seed and base controller (guard on)",
                             "302 yeniden koşu: tohum ve temel kontrolcüye göre ortalama AA "
                             "geçişi (koruma açık)"),
        ("Mean over the 10 EVs of a run; improvement per seed = 1 − preempt / base.",
         "Bir koşunun 10 AA'sı üzerinden ortalama; tohum başına iyileşme = 1 − öncelikli / "
         "önceliksiz."),
        ("These per-seed pairs are what the Wilcoxon test in Tables C2 uses.",
         "C2 tablolarındaki Wilcoxon testi bu tohum çiftlerini kullanır."),
        ["ai/runs/emergency/*/302r_*/final/ev_trips.csv"], rows,
        [Col("Variant", "Variant"), Col("fixture", "Fixture", lambda r: FIX_SHORT[r["fixture"]]),
         Col("scale", "Demand", "{:.1f}"), Col("Controller", "Base controller"),
         Col("Seed", "Seed"), Col("base", "EV mean base (s)", "{:.0f}"),
         Col("pre", "EV mean preempt (s)", "{:.0f}"),
         Col("imp", "Improvement (mean, %)", "{:.1f}")]))  # fmt: skip


def sec_limits(doc: Doc, facts: dict) -> None:
    doc.h(2, "7. Limitations and open issues", "7. Sınırlamalar ve açık konular")
    items = [
        (
            "**Placeholder networks.** Every number is a relative comparison on toy_corridor, "
            "osm_corridor or osm_corridor_v1. The real network, confirmed TLS ids and calibrated O/D demand are pending "
            "from the simulation module; the onboarding kit (`python -m corridor_ai.onboarding`) is "
            "ready to convert them.",
            "**Yer tutucu ağlar.** Her sayı toy_corridor, osm_corridor veya osm_corridor_v1 üzerinde göreli bir "
            "karşılaştırmadır. Gerçek ağ, onaylı TLS kimlikleri ve kalibre O/D talebi simülasyon "
            "modülünden bekleniyor; uyum kiti (`python -m corridor_ai.onboarding`) bunları "
            "dönüştürmeye hazır.",
        ),
        (
            "**Issue #4 (spillback-aware preemption), open.** With fixed-time base control on OSM, "
            "preemption caused gridlock in 2 of 10 held-out seeds. The experimental guard helped on "
            "debug seeds but not on held-out seeds (Table C4), so it ships off. On osm_corridor_v1 "
            "preemption caused no gridlock in any run (Table E5), without the guard. Must still be "
            "checked on the real network.",
            "**#4 (geri taşmaya duyarlı öncelik), açık.** OSM'de sabit süreli temel kontrolle öncelik "
            "10 görülmemiş tohumun 2'sinde kilitlenmeye yol açtı. Deneysel koruma hata ayıklama "
            "tohumlarında yardımcı oldu ama görülmemiş tohumlarda olmadı (Tablo C4); bu yüzden kapalı "
            "geliyor. osm_corridor_v1'de koruma olmadan hiçbir koşuda öncelik kilitlenmeye yol açmadı "
            "(Tablo E5). Gerçek ağda yine kontrol edilmeli.",
        ),
        (
            "**Webster saturation flow.** 1800 veh/h/lane is an ASSUMPTION; the best value lies at "
            "the edge of the swept range in 3 of 4 cases and the toy DQN-vs-Webster ranking depends "
            "on it (Table B10). Measured values per approach are requested from the analysis module.",
            "**Webster doygunluk akımı.** 1800 araç/sa/şerit bir VARSAYIMDIR; en iyi değer 4 durumun "
            "3'ünde taranan aralığın kenarında ve toy'da DQN–Webster sıralaması buna bağlı (Tablo "
            "B10). Yaklaşım başına ölçülmüş değerler analiz modülünden istendi.",
        ),
        (
            "**IPPO.** On osm_corridor_v1 the training stall did not occur, not even in the saturated "
            "stress peak (Tables V3, V4, V7), but IPPO is slightly worse than fixed-time there (Table V6). On the old osm_corridor, the "
            "30-min-trained IPPO gridlocks OSM over 1 h, and retraining on 1-h "
            "episodes did not fix it (Tables B6–B8): under high demand the PPO updates vanish while "
            "value error and teleports explode. DQN remains the main learned controller. Next "
            "levers: reward shaping that penalises spillback, a centralised critic (MAPPO), "
            "curriculum on demand.",
            "**IPPO.** osm_corridor_v1'de eğitim durması doygun stres zirvesinde bile görülmedi (Tablo V3, V4, V7), "
            "ancak IPPO orada sabit süreliden biraz kötü (Tablo V6). Eski osm_corridor'da 30 dk ile eğitilmiş IPPO OSM'yi 1 saatte kilitliyor ve 1 sa bölümlerle "
            "yeniden eğitim bunu düzeltmedi (Tablo B6–B8): yüksek talepte PPO güncellemeleri "
            "kayboluyor, değer hatası ve ışınlanma patlıyor. DQN ana öğrenen kontrolcü olarak "
            "kalıyor. Sonraki adımlar: geri taşmayı cezalandıran ödül, merkezi eleştirmen (MAPPO), "
            "talep üzerinde müfredat.",
        ),
        (
            "**IZUM data gaps.** IZUM has no consecutive 15-min windows, so the 15-min forecast is "
            "validated on simulated detectors (IZUM-calibrated) and only a day-ahead check runs on "
            "real counts. Accident-aware alerts need accident training data.",
            "**İZUM veri boşlukları.** İZUM'da ardışık 15 dk pencereleri yok; bu yüzden 15 dk "
            "tahmini simüle dedektörlerde (İZUM'la kalibre) doğrulandı, gerçek sayımlarda yalnız gün "
            "öncesi kontrol yapıldı. Kaza farkında uyarılar kaza eğitim verisi gerektiriyor.",
        ),
        (
            "**Statistics.** 10 seeds per condition; Wilcoxon tests are not corrected for multiple "
            "comparisons. On toy and osm_corridor DQN has one training seed only; on osm_corridor_v1 it has three.",
            "**İstatistik.** Koşul başına 10 tohum; Wilcoxon testleri çoklu karşılaştırma için "
            "düzeltilmedi. DQN'in toy ve osm_corridor'da yalnız bir, osm_corridor_v1'de üç eğitim tohumu var.",
        ),
        (
            "**LLM.** Evaluated on synthetic logs only; the grounding validator is lexical.",
            "**LLM.** Yalnız sentetik loglarda değerlendirildi; dayanak doğrulayıcı sözcük tabanlı.",
        ),
    ]
    items[1:1] = v1b.limits(facts)
    for en, tr in items:
        doc.p("- " + en, "- " + tr)


# ======================================================================= main
def build(args) -> Path:
    out = Path(args.out)
    figdir = out / "figures"
    figdir.mkdir(parents=True, exist_ok=True)
    if not (RUNS_DIR / "reporting/prototype_drift.json").exists():
        from corridor_ai.reporting.prototype_drift import main as proto  # noqa: PLC0415

        proto()
    R = Runs()
    facts: dict = {}
    stated = {1: "66 + 14", 3: "95 (76 + 19)", 7: "104", 8: "120", 9: "169 (145 + 24)",
              12: "147 unit", 13: "150 unit", 14: "150 unit", 15: "147 unit"}  # fmt: skip
    facts["history"] = (
        []
        if args.skip_history
        else [h | {"stated": stated.get(h["pr"], "–")} for h in tests_history.history()]
    )
    junit = None
    tmp = Path(tempfile.mkdtemp(prefix="report_tests_"))
    if not args.skip_tests:
        facts["tests_now"] = tests_history.run_suite(tmp)
        junit = tmp / "junit_unit.xml"
    facts["safety"] = safety_families(R)
    doc = Doc(out, Path(args.tr_out))
    doc.h(
        1,
        "Izmir Smart Corridor: AI module results report v0.3 (TASK-301, 302, 303)",
        "İzmir Akıllı Koridor: yapay zekâ modülü sonuç raporu v0.3 (TASK-301, 302, 303)",
    )
    doc.p(
        f"> **All results are relative improvements on placeholder simulation networks "
        f"(toy_corridor, osm_corridor, osm_corridor_v1), not the real digital twin.** Built "
        f"{datetime.now():%Y-%m-%d} by `python -m corridor_ai.reporting.build_report` from the "
        f"measured outputs in `ai/runs/` only; no number is estimated. Decimal separator: point.",
        f"> **Tüm sonuçlar yer tutucu simülasyon ağlarında (toy_corridor, osm_corridor, osm_corridor_v1) göreli "
        f"iyileşmelerdir; gerçek dijital ikiz değildir.** {datetime.now():%Y-%m-%d} tarihinde "
        f"`python -m corridor_ai.reporting.build_report` ile yalnız `ai/runs/` içindeki ölçülmüş "
        f"çıktılardan üretildi; hiçbir sayı tahmin edilmedi. Ondalık ayırıcı: nokta.",
    )
    doc.h(2, "1. Executive summary", "1. Yönetici özeti")
    sc_at = len(doc.blocks)
    sec_setup(doc, R)
    sec_safety(doc, R, args, facts)
    sec_301(doc, R, facts, figdir)
    v1b.sec_peaks(doc, facts, figdir)
    v1b.sec_probe(doc, facts)
    sec_302(doc, R, facts, figdir)
    v1b.sec_302_v1(doc, facts, figdir)
    sec_303(doc, R, facts, figdir, junit)
    sec_limits(doc, facts)
    inc = inconsistencies(R, facts) + v1b.inconsistency_rows(facts)
    doc.h(
        2,
        "8. Inconsistencies between documents and raw data",
        "8. Belgeler ile ham veri arasındaki tutarsızlıklar",
    )
    doc.table(Table(
        "X1_inconsistencies", ("Statements in PRs / README that differ from the raw outputs",
                               "PR / README ifadelerinden ham çıktılardan farklı olanlar"),
        ("Each row: where the statement is, what it says, what the raw data says, and what this "
         "report uses.", "Her satır: ifadenin yeri, ne dediği, ham verinin ne dediği ve bu "
                         "raporun neyi kullandığı."),
        ("None of them changes a conclusion; this report always uses the raw data.",
         "Hiçbiri bir sonucu değiştirmiyor; bu rapor her zaman ham veriyi kullanır."),
        ["PR descriptions (gh pr view)", "ai/README.md", "ai/runs/"], inc,
        [Col("Where", "Where"), Col("Stated", "Stated"), Col("Raw data", "Raw data"),
         Col("Resolution", "Resolution")]))  # fmt: skip
    sec_appendix(doc, R)
    add_v1_appendix(doc, R)
    # executive summary at the top
    S = scorecard(R, facts)
    tail = doc.blocks[sc_at:]
    doc.blocks = doc.blocks[:sc_at]
    n_ok = sum(r["Status"].startswith("✅") for r in S)
    n_part = sum(r["Status"].startswith("🟡") for r in S)
    n_no = sum(r["Status"].startswith("❌") for r in S)
    n_wait = sum(r["Status"].startswith("⏳") for r in S)
    doc.p(
        f"Of {len(S)} criteria and KPIs, **{n_ok} are met, {n_part} partially met, {n_no} not "
        f"met and {n_wait} not yet measurable**. In one sentence each: the safety layer works "
        f"(0 violations in every run); on the rebuilt OSM network (v1) DQN and IPPO beat "
        f"fixed-time and Webster on every seed at every demand, but in the calibrated morning "
        f"peaks (new in v0.3) the entries saturate and the controllers differ by only a few per "
        f"cent; the emergency green wave never reaches 50 % on v1 (best "
        f"{facts['302v1_sum']['best']:.0f} % with all 11 lights against fixed-time), and "
        f"extending it from the 6 pilots to all 11 lights of the route roughly doubles its gain; "
        f"forecasting and the LLM briefings meet their "
        f"criteria on simulated and synthetic data.",
        f"{len(S)} kriter ve KPI'nın durumu: **karşılanan {n_ok}, kısmen karşılanan {n_part}, "
        f"karşılanmayan {n_no}, henüz ölçülemeyen {n_wait}**. Her biri tek cümleyle: güvenlik "
        f"katmanı çalışıyor (her koşuda 0 ihlal); yeniden kurulan OSM ağında (v1, bu sürümde yeni) "
        f"DQN ve IPPO her talepte, her tohumda sabit süreliyi ve Webster'ı geçiyor, ancak "
        f"kalibre sabah zirvelerinde (v0.3'te yeni) girişler doyuyor ve kontrolcüler arasındaki "
        f"fark yalnızca birkaç yüzde; acil yeşil dalga v1'de hiçbir koşulda %50'ye ulaşmıyor "
        f"(en iyisi 11 ışıkla sabit süreliye karşı %{facts['302v1_sum']['best']:.0f}) ve dalgayı "
        f"6 pilottan güzergâhtaki 11 ışığa genişletmek kazancı yaklaşık iki katına çıkarıyor; tahmin ve LLM "
        f"brifingleri simüle ve sentetik veride kriterlerini karşılıyor.",
    )
    add_scorecard(doc, S)
    doc.blocks += tail
    _tr_scorecard(doc)
    doc.write()
    _write_figure_list(doc, out)
    return out


_SC_PHRASES = [  # applied in order, only to the Turkish scorecard cells
    ("DQN on OSM v1", "DQN, OSM v1'de"),
    ("Earlier:", "Önceki:"),
    ("three networks", "üç ağ"),
    ("(Tables B4, V5)", "(Tablo B4, V5)"),
    (
        "every run ends better than its first evaluation",
        "her koşu ilk değerlendirmesinden daha iyi bitiyor",
    ),
    (
        "preemption-induced gridlocks with the guard on",
        "önceliğin yol açtığı kilitlenme (koruma açık)",
    ),
    ("with it off", "koruma kapalı"),
    ("fixed-time and DQN base", "sabit süreli ve DQN temeli"),
    ("fixed-time base", "sabit süreli temel"),
    ("learned base", "öğrenen temel"),
    ("working training on the corridor", "koridorda çalışan eğitim"),
    ("training runs (IPPO and DQN), both fixtures", "eğitim koşusu (IPPO ve DQN), iki fikstür"),
    ("TensorBoard logs for all", "TensorBoard kaydı, tüm"),
    ("runs; Figures", "koşu; Şekil"),
    ("plots exist", "grafikler mevcut"),
    ("no worse than fixed-time over 1 h", "1 saatte sabit süreliden kötü değil"),
    ("s vs fixed-time", "s; sabit süreli"),
    ("× 10 EVs, 1 h", "× 10 AA, 1 sa"),
    ("vs fixed-time at peak", "sabit süreliye göre, zirvede"),
    ("vs fixed-time", "sabit süreliye göre"),
    ("vs Webster on OSM", "OSM'de Webster'a göre"),
    ("DQN at peak", "DQN zirvede"),
    ("IPPO 1-h-trained", "IPPO (1 sa eğitimli)"),
    ("not significant", "anlamlı değil"),
    ("significant", "anlamlı"),
    ("violations; queues recover", "ihlal; kuyruklar toparlanır"),
    ("violations", "ihlal"),
    ("drift in", "kayma,"),
    ("runs/episodes", "koşu/bölüm"),
    ("recovered ≤ 180 s", "≤ 180 sn'de toparlanan"),
    ("beat naive and seasonal-naive", "naive ve mevsimsel naive'i geç"),
    ("best on 12/12 detectors", "12/12 dedektörde en iyi"),
    ("useful alerts", "işe yarar uyarılar"),
    ("best F1", "en iyi F1"),
    ("precision", "kesinlik"),
    ("recall", "duyarlılık"),
    ("incidents", "olay"),
    ("EVs", "AA"),
    ("0 ungrounded", "0 dayanaksız"),
    ("adversarial errors rejected", "reddedilen çekişmeli hata"),
    ("real network + calibrated demand", "gerçek ağ + kalibre talep"),
    ("not measured", "ölçülmedi"),
    ("best valid", "en iyi geçerli"),
    ("1-h horizon", "1 sa ufuk"),
    ("demand", "talep"),
    ("seeds", "tohum"),
    (" min", " dk"),
    ("all families (Table A2)", "tüm aileler (Tablo A2)"),
    ("toy + OSM placeholders", "toy + OSM yer tutucu"),
    ("302 rerun", "302 yeniden koşu"),
    ("28 simulated days, IZUM-calibrated", "28 simüle gün, İZUM ile kalibre"),
    ("54 events", "54 olay"),
    ("20 synthetic scenarios", "20 sentetik senaryo"),
    ("(peak)", "(zirve)"),
    ("OSM vs DQN", "OSM'de DQN'e göre"),
    ("vs DQN", "DQN'e göre"),
    ("(Table B4)", "(Tablo B4)"),
    (" vs naive", ", naive"),
    (" vs ", " / "),
]


def _tr_phrases(s: str) -> str:
    for en, tr in _SC_PHRASES:
        s = s.replace(en, tr)
    return s


def _tr_scorecard(doc: Doc) -> None:
    """Use the Turkish criterion and explanation in the Turkish rendering of T00."""
    t = next(t for t in doc.tables if t.tid == "T00_scorecard")
    cols = []
    for c in t.cols:
        if c.key in ("Criterion", "Explanation"):
            k = c.key
            cols.append(Col(k, c.en, lambda r, k=k: r[f"{k}_tr"] if r.get("_tr") else r[k]))
        elif c.key in ("Target", "Measured result", "Condition"):
            k = c.key
            cols.append(Col(k, c.en, lambda r, k=k: _tr_phrases(r[k]) if r.get("_tr") else r[k]))
        else:
            cols.append(c)
    t.cols = cols
    orig = doc._render_table

    def render(tbl, lang, n, _orig=orig):
        if tbl.tid == "T00_scorecard":
            for r in tbl.rows:
                r["_tr"] = lang == 1
            s = _orig(tbl, lang, n)
            for r in tbl.rows:
                r.pop("_tr", None)
            return s
        return _orig(tbl, lang, n)

    doc._render_table = render  # type: ignore[method-assign]


def _write_figure_list(doc: Doc, out: Path) -> None:
    lines = ["# Figures", "", "| File | Caption |", "|---|---|"]
    for _fid, path, cap in doc.figures:
        lines.append(f"| `figures/{path.name}` | {cap[0]} |")
    (out / "FIGURES.md").write_text("\n".join(lines) + "\n", "utf-8")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--out", default=str(OUT_DIR))
    p.add_argument("--tr-out", default=str(TR_PATH))
    p.add_argument("--skip-tests", action="store_true", help="do not run the test suite")
    p.add_argument("--skip-history", action="store_true", help="skip the per-PR test counts")
    args = p.parse_args(argv)
    out = build(args)
    print(f"report: {out / 'REPORT.md'}\nturkish: {args.tr_out}")


if __name__ == "__main__":
    main()
