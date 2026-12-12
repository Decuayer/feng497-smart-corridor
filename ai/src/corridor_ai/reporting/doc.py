"""Bilingual (English / Turkish) Markdown report with one CSV per table."""

# ruff: noqa: E501  (bilingual report prose and header tables; splitting hurts reading)

from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

Text = tuple[str, str]  # (English, Turkish)

# Column headers in Turkish; headers missing here stay in English.
TR_COLS = {
    "Controller": "Kontrolcü", "Fixture": "Fikstür", "Demand": "Talep", "Scale": "Talep",
    "Seeds": "Tohum", "Runs": "Koşu", "Episodes": "Bölüm", "Seed": "Tohum",
    "Mean waiting (s/veh)": "Ort. bekleme (sn/araç)", "Travel time (s/veh)": "Yolculuk süresi (sn/araç)",
    "Time loss (s/veh)": "Zaman kaybı (sn/araç)", "Stops (per veh)": "Duruş (araç başına)",
    "CO₂ (g/km)": "CO₂ (g/km)", "Completed trips (veh)": "Tamamlanan yolculuk (araç)",
    "Unfinished (veh)": "Bitmeyen (araç)", "Teleports (veh)": "Işınlanma (araç)",
    "Safety violations": "Güvenlik ihlali", "Drift (mismatches)": "Kayma (uyumsuzluk)",
    "Status": "Durum", "Target": "Hedef", "Measured result": "Ölçülen sonuç",
    "Condition": "Koşul", "Explanation": "Açıklama", "Criterion": "Kriter",
    "Source": "Kaynak", "Family": "Deney ailesi", "Item": "Öğe", "Value": "Değer",
    "Definition": "Tanım", "Metric": "Metrik", "Unit": "Birim",
    "vs": "karşı", "Δ waiting (%)": "Δ bekleme (%)", "p (waiting)": "p (bekleme)",
    "Seeds won (waiting)": "Kazanılan tohum (bekleme)", "Δ travel (%)": "Δ yolculuk (%)",
    "p (travel)": "p (yolculuk)", "Seeds won (travel)": "Kazanılan tohum (yolculuk)",
    "Base controller": "Temel kontrolcü", "Variant": "Varyant",
    "EV median base (s)": "AA medyan, önceliksiz (sn)", "EV median preempt (s)": "AA medyan, öncelikli (sn)",
    "Improvement (median, %)": "İyileşme (medyan, %)", "Improvement (mean, %)": "İyileşme (ortalama, %)",
    "Wilcoxon p": "Wilcoxon p", "≥ 50 %?": "≥ %50?", "Recovered ≤ 180 s (%)": "≤ 180 sn'de toparlanan (%)",
    "Censored releases": "Sansürlü bırakma", "Non-EV travel Δ (%)": "Diğer araç yolculuk Δ (%)",
    "Non-EV waiting Δ (%)": "Diğer araç bekleme Δ (%)",
    "Gridlocked runs base / preempt": "Kilitlenen koşu önceliksiz / öncelikli",
    "Induced gridlocks": "Önceliğin yol açtığı kilitlenme", "EVs": "AA sayısı",
    "Model": "Model", "MAE": "MAE", "RMSE": "RMSE", "MAPE (%)": "MAPE (%)", "MASE": "MASE",
    "Detector": "Dedektör", "Method": "Yöntem", "Alert level P ≥": "Uyarı eşiği P ≥",
    "Precision": "Kesinlik", "Recall": "Duyarlılık", "F1": "F1", "Alerts": "Uyarı",
    "Onsets anticipated": "Önceden yakalanan başlangıç", "Provider": "Sağlayıcı",
    "Log set": "Log seti", "Incident recall": "Olay duyarlılığı", "EV recall": "AA duyarlılığı",
    "Sensor faults": "Sensör arızası", "Forecast alerts": "Tahmin uyarıları",
    "False incident alerts": "Yanlış olay uyarısı", "Ungrounded items": "Dayanaksız öğe",
    "First attempt passes": "İlk denemede geçen", "Retries": "Yeniden deneme",
    "Fallbacks": "Şablona düşme", "Mean s / briefing": "Ort. sn / brifing",
    "Median s / briefing": "Medyan sn / brifing", "Test case": "Test durumu",
    "Injected error": "Eklenen hata", "Rejected?": "Reddedildi mi?", "PR": "PR",
    "Date": "Tarih", "Commit": "Commit", "Unit tests": "Birim testi", "SUMO tests": "SUMO testi",
    "Total": "Toplam", "Stated in PR": "PR'da belirtilen", "Suite": "Paket",
    "Passed": "Geçen", "Failed": "Başarısız", "Skipped": "Atlanan", "Time (s)": "Süre (sn)",
    "Where": "Nerede", "Stated": "Belirtilen", "Raw data": "Ham veri", "Resolution": "Çözüm",
    "Run": "Koşu", "Algorithm": "Algoritma", "First eval waiting (s)": "İlk değ. bekleme (sn)",
    "Last 5 evals waiting (s)": "Son 5 değ. bekleme (sn)", "First eval return": "İlk değ. ödül",
    "Last 5 evals return": "Son 5 değ. ödül", "Training wall time (min)": "Eğitim süresi (dk)",
    "Saturation flow (veh/h/lane)": "Doygunluk akımı (araç/sa/şerit)",
    "Mean cycle (s)": "Ort. devre (sn)", "Δ vs fixed-time (%)": "Sabit süreye göre Δ (%)",
    "Demand bin": "Talep aralığı", "Share KL < 1e-4 (%)": "KL < 1e-4 payı (%)",
    "Median value loss": "Medyan değer kaybı", "Mean teleports": "Ort. ışınlanma",
    "Training": "Eğitim", "No preemption (s)": "Önceliksiz (sn)", "With preemption (s)": "Öncelikli (sn)",
    "Ceiling vs DQN base (%)": "DQN'e göre tavan (%)", "Ceiling vs IPPO base (%)": "IPPO'ya göre tavan (%)",
    "Ceiling vs fixed-time base (%)": "Sabit süreye göre tavan (%)",
    "Guard": "Koruma", "Debug seeds": "Hata ayıklama tohumları", "Phase mismatches": "Faz uyumsuzluğu",
    "Checks": "Kontrol", "Layer": "Katman", "Yellow / all-red": "Sarı / tümü kırmızı",
    "Network": "Ağ", "Fixed-time waiting (s)": "Sabit süreli bekleme (sn)",
    "IPPO waiting (s)": "IPPO bekleme (sn)", "Teleports, fixed-time": "Işınlanma, sabit süreli",
    "Teleports, IPPO": "Işınlanma, IPPO",
    "Not inserted at end (veh)": "Sonda girmeyen (araç)", "Median KL": "Medyan KL",
    "Entropy, first → last 5": "Entropi, ilk → son 5", "Return, first → last 10": "Ödül, ilk → son 10",
    "Waiting (s), first → last 10": "Bekleme (sn), ilk → son 10", "Green-wave lights": "Yeşil dalga ışıkları",
    "Pairs": "Çift", "Recovered ≤ 180 s, six pilots (%)": "≤ 180 sn'de toparlanan, altı pilot (%)",
    "EV median, 6 lights (s)": "AA medyan, 6 ışık (sn)", "EV median, 11 lights (s)": "AA medyan, 11 ışık (sn)",
    "Improvement, 6 lights (%)": "İyileşme, 6 ışık (%)", "Improvement, 11 lights (%)": "İyileşme, 11 ışık (%)",
    "Gain (pp)": "Kazanç (yp)", "Seeds better": "Daha iyi tohum", "Expected": "Beklenen",
    "Present": "Mevcut", "Missing": "Eksik", "Lost pairs (policy seed)": "Kaybedilen çiftler (politika tohum)",
    "Version": "Sürüm", "Task": "Görev", "Iteration": "Yineleme", "Horizon (s)": "Ufuk (sn)",
}  # fmt: skip


@dataclass
class Col:
    key: str
    en: str
    fmt: Any = "{}"  # format string or callable(row) -> str
    best: str | None = None  # "min" | "max" | "absmin"
    ci: str | None = None  # key of a ± column


@dataclass
class Table:
    tid: str
    title: Text
    how: Text
    what: Text
    sources: list[str]
    rows: list[dict]
    cols: list[Col]
    group: str | None = None  # best value per group (e.g. per demand scale)
    note: Text | None = None


@dataclass
class Doc:
    out: Path
    tr_path: Path
    blocks: list[tuple[str, Any]] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    figures: list[tuple[str, Path, Text]] = field(default_factory=list)

    # ---- content
    def h(self, level: int, en: str, tr: str) -> None:
        self.blocks.append(("h", (level, en, tr)))

    def p(self, en: str, tr: str) -> None:
        self.blocks.append(("p", (en, tr)))

    def table(self, t: Table) -> Table:
        self.blocks.append(("t", t))
        self.tables.append(t)
        return t

    def figure(self, fid: str, path: Path, caption: Text) -> None:
        self.blocks.append(("f", (fid, path, caption)))
        self.figures.append((fid, path, caption))

    # ---- rendering
    @staticmethod
    def _cell(c: Col, row: dict) -> str:
        v = row.get(c.key)
        if callable(c.fmt):
            return c.fmt(row)
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return "–"
        s = c.fmt.format(v)
        if (
            c.ci
            and row.get(c.ci) is not None
            and not (isinstance(row[c.ci], float) and math.isnan(row[c.ci]))
        ):
            s += " ± " + c.fmt.format(row[c.ci])
        return s

    @staticmethod
    def _best_mask(t: Table) -> dict[tuple[int, str], bool]:
        mask = {}
        groups: dict[Any, list[int]] = {}
        for i, r in enumerate(t.rows):
            groups.setdefault(r.get(t.group) if t.group else 0, []).append(i)
        for c in t.cols:
            if not c.best:
                continue
            for idx in groups.values():
                vals = []
                for i in idx:
                    if t.rows[i].get("_nobold"):
                        continue  # reference or invalid row: never marked best
                    v = t.rows[i].get(c.key)
                    if isinstance(v, int | float) and not isinstance(v, bool) and not math.isnan(v):
                        vals.append((abs(v) if c.best == "absmin" else v, i))
                if len(vals) < 2 or len({v for v, _ in vals}) == 1:
                    continue  # nothing to compare, or all equal
                pick = max if c.best == "max" else min
                b = pick(v for v, _ in vals)
                for v, i in vals:
                    if math.isclose(v, b, rel_tol=1e-9, abs_tol=1e-12):
                        mask[(i, c.key)] = True
        return mask

    def _render_table(self, t: Table, lang: int, n: int) -> str:
        lab = ("Table", "Tablo")[lang]
        out = [f"**{lab} {n} ({t.tid}). {t.title[lang]}**", ""]
        heads = [c.en if lang == 0 else TR_COLS.get(c.en, c.en) for c in t.cols]
        out.append("| " + " | ".join(heads) + " |")
        out.append("|" + "---|" * len(heads))
        mask = self._best_mask(t)
        for i, r in enumerate(t.rows):
            cells = []
            for c in t.cols:
                s = self._cell(c, r)
                if lang == 1:
                    s = tr_values(s)
                cells.append(f"**{s}**" if mask.get((i, c.key)) and s != "–" else s)
            out.append("| " + " | ".join(cells) + " |")
        out.append("")
        how = ("How to read", "Nasıl okunur")[lang]
        what = ("What it shows", "Ne gösteriyor")[lang]
        src = ("Source", "Kaynak")[lang]
        csvl = ("CSV", "CSV")[lang]
        out.append(f"*{how}:* {t.how[lang]}  ")
        out.append(f"*{what}:* {t.what[lang]}  ")
        if t.note:
            out.append(f"*{('Note', 'Not')[lang]}:* {t.note[lang]}  ")
        out.append(f"*{src}:* " + ", ".join(f"`{s}`" for s in t.sources)
                   + f" · *{csvl}:* `tables/{t.tid}.csv`")  # fmt: skip
        out.append("")
        return "\n".join(out)

    def render(self, lang: int, fig_prefix: str) -> str:
        lines, tn, fn = [], 0, 0
        for kind, obj in self.blocks:
            if kind == "h":
                level, en, tr = obj
                lines += ["#" * level + " " + (en, tr)[lang], ""]
            elif kind == "p":
                lines += [obj[lang], ""]
            elif kind == "t":
                tn += 1
                lines.append(self._render_table(obj, lang, tn))
            elif kind == "f":
                fn += 1
                fid, path, cap = obj
                lab = ("Figure", "Şekil")[lang]
                lines += [f"![{fid}]({fig_prefix}{path.name})", "",
                          f"*{lab} {fn} ({fid}). {cap[lang]}*", ""]  # fmt: skip
        return "\n".join(lines).rstrip() + "\n"

    def write(self) -> None:
        tdir = self.out / "tables"
        tdir.mkdir(parents=True, exist_ok=True)
        for t in self.tables:
            df = pd.DataFrame(t.rows).drop(columns=["_nobold", "_tr"], errors="ignore")
            with open(tdir / f"{t.tid}.csv", "w", encoding="utf-8", newline="") as fh:
                fh.write(f"# {t.title[0]}. Relative results on placeholder fixtures, not the "
                         "real digital twin.\n")  # fmt: skip
                df.to_csv(fh, index=False, float_format="%.6g")
        (self.out / "REPORT.md").write_text(self.render(0, "figures/"), "utf-8")
        self.tr_path.parent.mkdir(parents=True, exist_ok=True)
        figs = os.path.relpath(self.out / "figures", self.tr_path.parent) + "/"
        self.tr_path.write_text(self.render(1, figs), "utf-8")


# Short cell values that should read in Turkish too.
_TR_VALUES = {
    "✅ met": "✅ karşılandı", "🟡 partially met": "🟡 kısmen karşılandı",
    "❌ not met": "❌ karşılanmadı", "⏳ not yet measurable": "⏳ henüz ölçülemez",
    "yes": "evet", "no": "hayır", "not measured": "ölçülmedi", "rejected": "reddedildi",
    "accepted (test failed)": "kabul edildi (test başarısız)", "on": "açık", "off": "kapalı",
    "no-yield": "yol vermeyen", "yield": "yol veren",
    "6 (pilots)": "6 (pilot)", "11 (whole route)": "11 (tüm güzergâh)",
    "on (first debug run)": "açık (ilk hata ayıklama koşusu)",
    "on, exit rule 'none' (shipped guard)": "açık, çıkış kuralı 'none' (gönderilen koruma)",
    "on, exit rule 'lookahead'": "açık, çıkış kuralı 'lookahead'",
    "not measured (tests skipped)": "ölçülmedi (testler atlandı)",
}  # fmt: skip


def tr_values(s: str) -> str:
    return _TR_VALUES.get(s, s)


def fmt_p(p: float) -> str:
    if p != p:
        return "–"
    if p < 1e-4:
        return f"{p:.1e}"
    return f"{p:.4f}"
