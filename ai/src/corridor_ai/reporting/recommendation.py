"""Fill the number blocks of the recommendation (English and Turkish) from results v2.0.

    python -m corridor_ai.reporting.recommendation [--results results.json]

The text is written by hand. Only what stands between `<!-- auto:NAME -->` and `<!-- /auto -->` is
replaced, so the two languages cannot disagree with the evaluation or with each other.
"""

# ruff: noqa: E501  (report prose)

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import AI_DIR, REPO_ROOT
from corridor_ai.congestion import impact as I
from corridor_ai.reporting.results_v2_0_report import md, num, signed

RESULTS = AI_DIR / "reports" / "results_v2.0" / "results.json"
DOCS = {
    "en": REPO_ROOT / "docs" / "congestion" / "RECOMMENDATION.md",
    "tr": REPO_ROOT / "presentation" / "recommendation_tr.md",
}
PEAKS = ("pm_peak_100", "am_peak_100")
# What the simulation cannot say: cost tier, effort and risk (engineering judgement, ASSUMPTION).
OPTIONS: dict[str, dict[str, tuple[str, str, str, str]]] = {
    "b1": {"en": ("B1: re-time the fixed plans", "quick win", "low: new plans in the existing controllers", "plans age when traffic changes"),
           "tr": ("B1: sabit planları yeniden ayarlamak", "hızlı kazanım", "düşük: mevcut kontrolcülere yeni plan", "trafik değişince planlar eskir")},
    "b2": {"en": ("B2: vehicle-actuated", "medium", "medium: detectors on every approach", "long greens feed full streets"),
           "tr": ("B2: araç uyarmalı", "orta", "orta: her yaklaşımda algılayıcı", "uzun yeşiller dolu sokakları besler")},
    "s1_cyclic": {"en": ("S1: max-pressure, fixed order", "medium", "medium: queue counts on every approach", "needs reliable counts"),
                  "tr": ("S1: max-pressure, sabit sıra", "orta", "orta: her yaklaşımda kuyruk sayımı", "güvenilir sayım ister")},
    "s1_acyclic": {"en": ("S1: max-pressure", "medium", "medium: queue counts on every approach", "side streets can wait longer; order of greens changes"),
                   "tr": ("S1: max-pressure", "orta", "orta: her yaklaşımda kuyruk sayımı", "yan sokaklar daha uzun bekleyebilir; yeşil sırası değişir")},
    "s2_dqn": {"en": ("S2: DQN (method of v1.0)", "medium", "high: training, monitoring, retraining", "hard to explain; depends on the training traffic"),
               "tr": ("S2: DQN (v1.0 yöntemi)", "orta", "yüksek: eğitim, izleme, yeniden eğitim", "açıklaması zor; eğitim trafiğine bağlı")},
    "s3": {"en": ("S3: congestion-aware MARL", "medium", "high: training, monitoring, retraining", "hard to explain; depends on the training traffic"),
           "tr": ("S3: tıkanıklığa duyarlı MARL", "orta", "yüksek: eğitim, izleme, yeniden eğitim", "açıklaması zor; eğitim trafiğine bağlı")},
    "+guard": {"en": ("S4: spillback guard", "quick win", "low: a rule on top", "can shorten a green that was still useful"),
               "tr": ("S4: geri taşma koruması", "hızlı kazanım", "düşük: ek bir kural", "hâlâ yararlı bir yeşili kısaltabilir")},
    "+gate": {"en": ("S5: gating at the boundary", "medium", "medium: area-wide vehicle count", "moves the queue to the boundary"),
              "tr": ("S5: sınırda giriş kontrolü", "orta", "orta: bölge genelinde araç sayımı", "kuyruğu sınıra taşır")},
    "|street_package": {"en": ("S6: street works (bus bays, no left turn at Çankaya)", "medium", "medium: kerb works, signs, enforcement", "needs a field decision; detours for left-turners"),
                        "tr": ("S6: sokak düzenlemesi (otobüs cepleri, Çankaya'da sola dönüş yasağı)", "orta", "orta: kaldırım işi, levha, denetim", "saha kararı gerekir; sola dönenler dolaşır")},
}  # fmt: skip
T = {
    "en": {"option": "Option", "cost": "Cost tier", "effort": "Complexity", "risk": "Main risk",
           "pm": "Evening overload, delay", "am": "Morning peak, delay", "side": "Side streets p95, evening",
           "bus": "Buses, evening", "step": "Step", "better": "clear", "flat": "not clear", "worse": "clearly worse",
           "item": "Quantity",
           "rows": ("Vehicle hours saved per working day", "Vehicle hours saved per year", "Fuel saved per year (litres)",
                    "CO₂ avoided per year (t)", "Value of the time (million TL per year)", "Value of the fuel (million TL per year)"),
           "with": "with"},
    "tr": {"option": "Seçenek", "cost": "Maliyet sınıfı", "effort": "Uygulama zorluğu", "risk": "Ana risk",
           "pm": "Akşam aşırı yükü, gecikme", "am": "Sabah zirvesi, gecikme", "side": "Yan sokaklar p95, akşam",
           "bus": "Otobüsler, akşam", "step": "Adım", "better": "belirgin", "flat": "belirgin değil", "worse": "belirgin kötü",
           "item": "Büyüklük",
           "rows": ("İş günü başına kazanılan araç-saat", "Yılda kazanılan araç-saat", "Yılda kazanılan yakıt (litre)",
                    "Yılda önlenen CO₂ (t)", "Zamanın değeri (milyon TL/yıl)", "Yakıtın değeri (milyon TL/yıl)"),
           "with": "ile"},
}  # fmt: skip


def effect(c: dict[str, Any] | None, t: dict[str, Any]) -> str:
    """−27.0 % (−31.0 to −23.0), clear"""
    if not c or c.get("pct") is None:
        return "–"
    word = {"better": t["better"], "worse": t["worse"]}.get(c["verdict"], t["flat"])
    lo, hi = c["pct"] - c["pct_ci95"], c["pct"] + c["pct_ci95"]
    return f"{signed(c['pct'], 1)} % ({signed(lo, 1)} … {signed(hi, 1)}), {word}"


def versus(res: dict[str, Any], scen: str, st: str, metric: str, base: str = "b0") -> dict | None:
    part = res["measures"] if "|" in st else res["strategies"]
    return part.get(scen, {}).get(st, {}).get(metric, {}).get("vs", {}).get(base)


def option_rows(res: dict[str, Any]) -> list[tuple[str, str]]:
    """(option key, evaluated strategy). Additions are shown on top of the package; every row is
    compared with today's plans on today's streets."""
    pkg = res["meta"]["package"]
    rows = [(k, f"{pkg}{k}" if k[0] in "+|" else k) for k in OPTIONS]
    return [r for r in rows if any(versus(res, s, r[1], "delay") for s in PEAKS)]


def appraisal(res: dict[str, Any], lang: str) -> str:
    t, pkg = T[lang], res["meta"]["package"]
    rows = []
    for key, st in option_rows(res):
        label, cost, effort, risk = OPTIONS[key][lang]
        if key[0] in "+|":
            base = OPTIONS[pkg][lang][0].split(":")[0]
            label = (
                f"{label}, {base} {t['with']}" if lang == "tr" else f"{label}, {t['with']} {base}"
            )
        rows.append([f"**{label}**" if st == pkg else label,
                     *(effect(versus(res, s, st, "delay"), t) for s in PEAKS),
                     effect(versus(res, PEAKS[0], st, "side_street"), t),
                     effect(versus(res, PEAKS[0], st, "bus"), t), cost, effort, risk])  # fmt: skip
    return md(
        [t["option"], t["pm"], t["am"], t["side"], t["bus"], t["cost"], t["effort"], t["risk"]],
        rows,
    )


def steps(res: dict[str, Any], lang: str) -> str:
    """The order in which a city would build it, each step against today's plans."""
    t, pkg = T[lang], res["meta"]["package"]
    names = [("b1", OPTIONS["b1"][lang][0])]
    if pkg != "b1":
        names.append((pkg, OPTIONS[pkg][lang][0]))
    names += [(f"{s}|street_package", f"{OPTIONS[s][lang][0]} + S6")
              for s in dict.fromkeys(("b1", pkg)) if versus(res, PEAKS[0], f"{s}|street_package", "delay")]  # fmt: skip
    rows = [[label, *(effect(versus(res, s, st, "delay"), t) for s in PEAKS),
             effect(versus(res, PEAKS[0], st, "side_street"), t)] for st, label in names]  # fmt: skip
    return md([t["step"], t["pm"], t["am"], t["side"]], rows)


def peaks_of(res: dict[str, Any], st: str) -> list[I.Peak]:
    out = []
    for s in PEAKS:
        d, c, f = (versus(res, s, st, k) for k in ("delay", "co2", "fuel"))
        out.append(I.Peak(*(I.ci(x["diff"], x["ci95"]) for x in (d, c, f)),
                          res["detail"][s]["b0"]["vehicle_km"]))  # fmt: skip
    return out


def yearly(res: dict[str, Any], st: str) -> dict[str, I.Range]:
    return I.per_year(peaks_of(res, st), **I.inputs())


def impact(res: dict[str, Any], lang: str) -> str:
    t, pkg = T[lang], res["meta"]["package"]
    cols = [s for s in ("b1", pkg, f"{pkg}|street_package") if versus(res, PEAKS[1], s, "delay")]
    cols = list(dict.fromkeys(cols))
    got = [yearly(res, s) for s in cols]
    keys = (("delay_veh_h_per_day", 1), ("delay_veh_h", 1), ("fuel_l", 1), ("co2_t", 1), ("time_tl", 1e6), ("fuel_tl", 1e6))  # fmt: skip

    def two(x: float) -> str:
        """Two significant digits: the inputs do not carry more."""
        r = float(f"{x:.2g}")
        return num(r, 0 if abs(r) >= 10 or r == int(r) else 1)

    rows = [[label, *(f"{two(g[k][0] / div)} … {two(g[k][1] / div)}" for g in got)]
            for label, (k, div) in zip(t["rows"], keys, strict=True)]  # fmt: skip
    heads = [OPTIONS[s.split("|")[0]][lang][0] + (" + S6" if "|" in s else "") for s in cols]
    return md([t["item"], *heads], rows)


def summary(res: dict[str, Any]) -> dict[str, Any]:
    """The same content for the dashboard's Results page; effects are read from the tables there."""
    pkg = res["meta"]["package"]
    cols = [
        s
        for s in ("b1", pkg, f"{pkg}|street_package")
        if all(versus(res, x, s, "delay") for x in PEAKS)
    ]
    return {
        "options": [{"strategy": st, "addition": key[0] in "+|",
                     **dict(zip(("label", "cost_tier", "complexity", "risk"), OPTIONS[key]["en"], strict=True))}
                    for key, st in option_rows(res)],
        "impact": [{"strategy": s, **yearly(res, s)} for s in dict.fromkeys(cols)],
    }  # fmt: skip


BLOCKS = {"appraisal": appraisal, "steps": steps, "impact": impact}
NUMBER = re.compile(r"(?<![\w.])([+−]?)(\d[\d,]*)(\.\d+)?( %)?")


def turkish(text: str) -> str:
    """1,300 -> 1.300 and −18.4 % -> −%18,4; names such as p95 and v1.0 stay."""
    return NUMBER.sub(
        lambda m: m[1]
        + ("%" if m[4] else "")
        + m[2].replace(",", ".")
        + (m[3] or "").replace(".", ","),
        text,
    )


MARK = re.compile(r"(<!-- auto:(\w+) -->\n).*?(<!-- /auto -->)", re.S)


def fill(text: str, res: dict[str, Any], lang: str) -> str:
    localise = turkish if lang == "tr" else str
    return MARK.sub(lambda m: f"{m[1]}\n{localise(BLOCKS[m[2]](res, lang))}\n\n{m[3]}", text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--results", type=Path, default=RESULTS)
    args = ap.parse_args(argv)
    res = json.loads(args.results.read_text("utf-8"))
    for lang, path in DOCS.items():
        path.write_text(fill(path.read_text("utf-8"), res, lang), "utf-8")
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
