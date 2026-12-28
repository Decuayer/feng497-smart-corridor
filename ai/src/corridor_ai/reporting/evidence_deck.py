"""Editable Turkish slide deck: presentation/Izmir-Smart-Corridor.pptx.

    python -m corridor_ai.reporting.evidence_deck [--results results.json] [--embed]

Every result on a slide is read from results.json, nothing is typed in by hand. Videos are linked
(the repository holds no large files); `--embed` also writes a copy with the videos inside to
_local/evidence/, for a talk from one file. Needs ai/requirements-evidence.txt.
"""

# ruff: noqa: E501  (slide text)

from __future__ import annotations

import argparse
import copy
import io
import json
import re
from pathlib import Path
from typing import Any

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import (
    XL_CHART_TYPE,
    XL_LABEL_POSITION,
    XL_LEGEND_POSITION,
    XL_TICK_LABEL_POSITION,
)
from pptx.enum.dml import MSO_THEME_COLOR as TC
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from corridor_ai.common.paths import AI_DIR, REPO_ROOT

PRES = REPO_ROOT / "presentation"
FIG, VIDEO, LOCAL = PRES / "figures", PRES / "video", REPO_ROOT / "_local" / "evidence"
THEME = {"dk1": "20292E", "lt1": "FFFFFF", "dk2": "17353B", "lt2": "EEF3F1", "accent1": "1F7A5C",
         "accent2": "9AA5A8", "accent3": "D9912B", "accent4": "C0392B", "accent5": "3B6EA5",
         "accent6": "6B7A80", "hlink": "1F7A5C", "folHlink": "6B7A80"}  # fmt: skip
W, H, M = 13.333, 7.5, 0.6
POSTERS = {
    "1_alsancak_aksam_sikisikligi.mp4": 40,
    "2_once_sonra.mp4": 10,
    "3_ambulans_yesil_dalga.mp4": 22,
}
STRATEGY = {"b0": "Bugünkü planlar", "b1": "B1: yeniden ayarlanan sabit planlar", "b2": "B2: araç uyarmalı",
            "s1_cyclic": "S1: max-pressure, sabit sıra", "s1_acyclic": "S1: max-pressure", "s1_fair": "S1 adil", "s3_select": "S3-seçim: öğrenen ışık seçimi",
            "s2_dqn": "S2: DQN", "s2_ippo": "S2: IPPO", "s3": "S3: tıkanıklığa duyarlı öğrenme"}  # fmt: skip
STATUS = {"met": "tuttu", "partial": "kısmen", "not_met": "tutmadı", "pending": "bekliyor"}
KPI = {"Average travel time (peak)": "Ortalama yolculuk süresi (zirve)", "Waiting time at the intersections": "Kavşaklarda bekleme",
       "CO₂ emissions": "CO₂ salımı", "Emergency vehicle travel time": "Ambulans süresi (S1 + yeşil dalga)",
       "Edge inference latency": "Kamera modeli gecikmesi", "Signal safety violations": "Sinyal güvenliği ihlali",
       "Fail-safe response": "Arıza güvenliği tepkisi", "Queueing, Webster from field values, CAPEX/OPEX": "Kuyruk analizi, CAPEX/OPEX"}  # fmt: skip


def tr(x: float, d: int = 0) -> str:
    """1234.5 -> 1.234,5"""
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def pct(x: float, d: int = 0) -> str:
    """-23.9 -> −%24"""
    return f"{'−' if x < 0 else '+'}%{tr(abs(x), d)}"


class Results:
    def __init__(self, path: Path) -> None:
        self.r = json.loads(path.read_text("utf-8"))
        self.meta = self.r["meta"]
        self.twin = re.search(r"izmir_twin_v\d", self.meta["source"])[0]
        seeds = self.meta["seeds"]
        self.source = (f"Simülasyon, saha sonucu değildir · SUMO dijital ikizi {self.twin} · "
                       f"{len(seeds)} test tohumu ({seeds[0]}–{seeds[-1]}) · çubuklar: %95 güven aralığı")  # fmt: skip

    def row(self, scen: str, st: str, metric: str) -> dict[str, Any]:
        part = self.r["measures"] if "|" in st else self.r["strategies"]
        return part[scen][st][metric]

    def mean(self, scen: str, st: str, metric: str) -> float:
        return self.row(scen, st, metric)["mean"]

    def vs(self, scen: str, st: str, metric: str = "delay", base: str = "b0") -> dict[str, Any]:
        return self.row(scen, st, metric)["vs"][base]

    def ev(self, scen: str, st: str, variant: str) -> dict[str, Any]:
        return next(e for e in self.r["emergency"]
                    if (e["scenario"], e["strategy"], e["variant"]) == (scen, st, variant))  # fmt: skip


class Final:
    """Results v3.0: corrected demand, seeds 1100-1111."""

    def __init__(self, path: Path = AI_DIR / "reports" / "results_v3.0" / "results.json") -> None:
        self.r = json.loads(path.read_text("utf-8"))
        self.meta = self.r["meta"]
        seeds = self.meta["seeds"]
        self.source = (f"Simülasyon, saha sonucu değildir · SUMO dijital ikizi izmir_twin_v2 · sonuçlar v3.0 · "
                       f"{len(seeds)} test tohumu ({seeds[0]}–{seeds[-1]}) · çubuklar: %95 güven aralığı")  # fmt: skip

    def mean(self, scen: str, st: str, metric: str) -> float:
        return self.r["means"][metric][scen][st]["mean"]

    def vs(self, scen: str, st: str, metric: str = "delay") -> dict[str, Any]:
        return self.r["vs_b0"][metric][scen][st]

    def ev(self, scen: str, variant: str, st: str = "b0") -> dict[str, Any]:
        return next(e for e in self.r["emergency"]
                    if (e["scenario"], e["strategy"], e["variant"]) == (scen, st, variant))  # fmt: skip


class Deck:
    def __init__(self, embed: bool) -> None:
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(W), Inches(H)
        self.embed = embed
        self._theme()

    def _theme(self) -> None:
        master = self.p.slide_master
        part = next(
            r.target_part for r in master.part.rels.values() if r.reltype.endswith("/theme")
        )
        root = etree.fromstring(part.blob)
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        root.set("name", "Izmir Smart Corridor")
        for name, value in THEME.items():
            el = root.find(f".//a:clrScheme/a:{name}", ns)
            for c in list(el):
                el.remove(c)
            etree.SubElement(el, qn("a:srgbClr")).set("val", value)
        for kind in ("majorFont", "minorFont"):
            root.find(f".//a:{kind}/a:latin", ns).set("typeface", "Calibri")
        part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        # one frame for every content slide: title, number and source line live in the layout
        keep = {"Title Only", "Title Slide"}
        for lay in list(self.p.slide_layouts):
            if lay.name not in keep:
                self.p.slide_layouts.remove(lay)
        for holder in (master, *self.p.slide_layouts):
            for sh in list(holder.placeholders):
                kind = sh.placeholder_format.type
                if "TITLE" in str(kind) and "SUB" not in str(kind):
                    self._box(sh, M, 0.42, W - 2 * M, 0.95)
                    self._style_title(sh)
                elif "SLIDE_NUMBER" in str(kind):
                    self._box(sh, W - M - 0.9, 6.98, 0.9, 0.3)
                elif "FOOTER" in str(kind):
                    self._box(sh, M, 6.98, W - 2 * M - 1.2, 0.3)
                elif "DATE" in str(kind):
                    sh._element.getparent().remove(sh._element)
                elif "SUBTITLE" in str(kind):
                    self._box(sh, M, 4.5, 5.6, 1.6)
                elif "BODY" in str(kind):
                    self._box(sh, M, 1.6, W - 2 * M, 5.1)

    @staticmethod
    def _box(sh, x, y, w, h) -> None:
        sh.left, sh.top, sh.width, sh.height = Inches(x), Inches(y), Inches(w), Inches(h)

    @staticmethod
    def _style_title(sh) -> None:
        tf = sh.text_frame
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        body = tf._txBody
        lst = body.find(qn("a:lstStyle"))
        for c in list(lst):
            lst.remove(c)
        lvl = etree.SubElement(lst, qn("a:lvl1pPr"))
        lvl.set("algn", "l")
        rpr = etree.SubElement(lvl, qn("a:defRPr"))
        rpr.set("sz", "3000")
        rpr.set("b", "1")
        fill = etree.SubElement(rpr, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:schemeClr")).set("val", "tx2")
        bp = body.find(qn("a:bodyPr"))
        bp.set("lIns", "0")
        for c in list(bp):
            bp.remove(c)
        etree.SubElement(bp, qn("a:normAutofit"))

    # ---- slides -------------------------------------------------------------------------------
    def slide(self, title: str, notes: str, source: str = "", dark: bool = False):
        lay = next(x for x in self.p.slide_layouts if x.name == "Title Only")
        s = self.p.slides.add_slide(lay)
        s.shapes.title.text = title
        s.notes_slide.notes_text_frame.text = notes
        if dark:
            bg = s.background.fill
            bg.solid()
            bg.fore_color.theme_color = TC.TEXT_2
            for r in s.shapes.title.text_frame.paragraphs[0].runs:
                r.font.color.theme_color = TC.BACKGROUND_1
        for ph in lay.placeholders:  # python-pptx does not copy footers and numbers
            kind = str(ph.placeholder_format.type)
            if "SLIDE_NUMBER" in kind or ("FOOTER" in kind and source):
                el = copy.deepcopy(ph._element)
                s.shapes._spTree.append(el)
                if "FOOTER" in kind:
                    sh = s.shapes[-1]
                    sh.text_frame.text = source
                    sh.text_frame.margin_left = 0
                    sh.text_frame.paragraphs[0].alignment = PP_ALIGN.LEFT
                    for r in sh.text_frame.paragraphs[0].runs:
                        r.font.size = Pt(10.5)
                        r.font.color.theme_color = TC.ACCENT_6
        return s

    def text(
        self, s, x, y, w, h, paras, size=16, color=TC.TEXT_1, bold=False, anchor=MSO_ANCHOR.TOP
    ):
        """`paras`: strings or lists of (text, {"b", "c", "s"}) runs; "- " starts a bullet."""
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap, tf.vertical_anchor = True, anchor
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, para in enumerate([paras] if isinstance(paras, str) else paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.space_after = Pt(size * 0.45)
            runs = [(para, {})] if isinstance(para, str) else para
            if runs[0][0].startswith("- "):
                runs = [(runs[0][0][2:], runs[0][1]), *runs[1:]]
                ppr = p._p.get_or_add_pPr()
                ppr.set("marL", "228600")
                ppr.set("indent", "-228600")
                etree.SubElement(ppr, qn("a:buFont")).set("typeface", "Arial")
                etree.SubElement(ppr, qn("a:buChar")).set("char", "•")
            for t, o in runs:
                r = p.add_run()
                r.text = t
                r.font.size = Pt(o.get("s", size))
                r.font.bold = o.get("b", bold)
                r.font.color.theme_color = o.get("c", color)
        return tb

    def stat(self, s, x, y, w, value: str, label: str, color=TC.ACCENT_1) -> None:
        self.text(s, x, y, w, 0.85, [[(value, {"b": True, "c": color, "s": 44})]])
        self.text(s, x, y + 0.85, w, 0.8, label, size=14)

    def card(self, s, x, y, w, h, head: str, body: str, number: str = "") -> None:
        box = s.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
        )
        box.adjustments[0] = 0.05
        box.fill.solid()
        box.fill.fore_color.theme_color = TC.BACKGROUND_2
        box.line.fill.background()
        box.shadow.inherit = False
        dy = 0.25
        if number:
            self.text(
                s,
                x + 0.25,
                y + 0.18,
                w - 0.5,
                0.6,
                [[(number, {"b": True, "c": TC.ACCENT_1, "s": 30})]],
            )
            dy = 0.82
        self.text(s, x + 0.25, y + dy, w - 0.5, 0.7, head, size=18, bold=True, color=TC.TEXT_2)
        two = len(head) * 0.125 > w - 0.5  # heading runs over two lines
        dy += 0.72 if two else 0.45
        self.text(s, x + 0.25, y + dy, w - 0.5, h - dy - 0.1, body, size=15)

    def picture(self, s, path: Path, x, y, w, h, alt: str):
        iw, ih = Image.open(path).size
        k = min(w / iw, h / ih)
        pw, ph = iw * k, ih * k
        data = str(path)
        if path.name.startswith("poster_"):  # photo-like: a JPEG is a tenth of the PNG
            data = io.BytesIO()
            Image.open(path).convert("RGB").save(data, "JPEG", quality=85)
        pic = s.shapes.add_picture(data, Inches(x + (w - pw) / 2), Inches(y + (h - ph) / 2), Inches(pw), Inches(ph))  # fmt: skip
        pic._element.nvPicPr.cNvPr.set("descr", alt)
        return pic

    def video(self, s, name: str, x, y, w, alt: str) -> None:
        """Poster of a video; a click opens the file next to the deck (or plays it, embedded)."""
        poster = FIG / f"poster_{Path(name).stem}.png"
        h = w * 9 / 16
        if self.embed and (VIDEO / name).exists():
            s.shapes.add_movie(str(VIDEO / name), Inches(x), Inches(y), Inches(w), Inches(h),
                               poster_frame_image=str(poster), mime_type="video/mp4")  # fmt: skip
            return
        pic = self.picture(s, poster, x, y, w, h, alt)
        pic.click_action.hyperlink.address = f"video/{name}"
        self.text(
            s,
            x,
            y + h + 0.08,
            w,
            0.3,
            f"Oynatmak için resme tıklayın: video/{name}",
            size=11,
            color=TC.ACCENT_6,
        )

    def bars(self, s, x, y, w, h, cats: list[str], series: list[tuple[str, list[float], list[float] | None, Any]],
             fmt: str = '0', title: str = "", highlight: int | None = None, legend: bool = False, labels: bool = True, axis: tuple[float, float] | None = None) -> None:  # fmt: skip
        data = CategoryChartData()
        data.categories = cats
        for name, values, _, _ in series:
            data.add_series(name, values)
        gf = s.shapes.add_chart(
            XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), data
        )
        ch = gf.chart
        gf._element.nvGraphicFramePr.cNvPr.set("descr", title)
        ch.font.size, ch.font.color.theme_color = Pt(13), TC.TEXT_1
        ch.has_title = bool(title)
        if title:
            ch.chart_title.text_frame.text = title
            r = ch.chart_title.text_frame.paragraphs[0].runs[0]
            r.font.size, r.font.bold = Pt(15), True
        ch.has_legend = legend
        if legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
        ch.category_axis.reverse_order = True
        ch.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.LOW
        ch.category_axis.format.line.color.theme_color = TC.ACCENT_2
        ch.category_axis.has_major_gridlines = False
        ch.value_axis.visible = False
        ch.value_axis.has_major_gridlines = False
        lo = min(v - (c[i] if c else 0) for _, vs, c, _ in series for i, v in enumerate(vs))
        hi = max(v + (c[i] if c else 0) for _, vs, c, _ in series for i, v in enumerate(vs))
        span = max(hi, 0) - min(lo, 0)
        ch.value_axis.minimum_scale = min(lo, 0) - (0.22 * span if lo < 0 else 0)
        ch.value_axis.maximum_scale = max(hi, 0) + (0.22 * span if hi > 0 else 0.02 * span)
        if axis:  # charts side by side share their scale
            ch.value_axis.minimum_scale, ch.value_axis.maximum_scale = axis
        plot = ch.plots[0]
        plot.gap_width, plot.overlap = 45, -5
        for ser, (_, vs, ci, color) in zip(plot.series, series, strict=True):
            ser.format.fill.solid()
            ser.format.fill.fore_color.theme_color = color
            ser.invert_if_negative = False
            for i in range(len(vs)):
                if highlight is not None and i != highlight:
                    pt = ser.points[i]
                    pt.format.fill.solid()
                    pt.format.fill.fore_color.theme_color = TC.ACCENT_2
            # value label beyond the whisker: a text label per point
            for i, v in enumerate(vs if labels else []):
                lab = ser.points[i].data_label
                lab.position = (
                    XL_LABEL_POSITION.INSIDE_BASE if ci else XL_LABEL_POSITION.OUTSIDE_END
                )
                tf = lab.text_frame
                tf.text = pct(v) if fmt == "pct" else tr(v)
                f = tf.paragraphs[0].runs[0].font
                f.size, f.bold = Pt(13), True
                on_bar = ci and abs(v) > 0.2 * span
                f.color.theme_color = (
                    TC.BACKGROUND_1 if on_bar and (highlight in (None, i)) else TC.TEXT_1
                )
            if ci:
                error_bars(ser._element, ci)

    def table(
        self,
        s,
        x,
        y,
        widths: list[float],
        rows: list[list[str]],
        colors: dict | None = None,
        size=14,
        row_h=0.42,
    ) -> None:
        shape = s.shapes.add_table(
            len(rows),
            len(widths),
            Inches(x),
            Inches(y),
            Inches(sum(widths)),
            Inches(row_h * len(rows)),
        )
        t = shape.table
        shape._element.graphic.graphicData.tbl.tblPr.remove(
            shape._element.graphic.graphicData.tbl.tblPr.find(qn("a:tableStyleId"))
        )
        for i, w in enumerate(widths):
            t.columns[i].width = Inches(w)
        for r, row in enumerate(rows):
            t.rows[r].height = Inches(row_h)
            for c, val in enumerate(row):
                cell = t.cell(r, c)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.margin_top = cell.margin_bottom = Inches(0.03)
                cell.fill.solid()
                cell.fill.fore_color.theme_color = (
                    TC.TEXT_2 if r == 0 else (TC.BACKGROUND_2 if r % 2 else TC.BACKGROUND_1)
                )
                cell.text = val
                run = cell.text_frame.paragraphs[0].runs[0] if val else None
                if run:
                    run.font.size, run.font.bold = (
                        Pt(size),
                        r == 0 or (colors or {}).get(val) is not None,
                    )
                    run.font.color.theme_color = (
                        TC.BACKGROUND_1 if r == 0 else (colors or {}).get(val, TC.TEXT_1)
                    )


def error_bars(ser, ci: list[float]) -> None:
    ns = "http://schemas.openxmlformats.org/drawingml/2006/chart"
    pts = "".join(f'<c:pt idx="{i}"><c:v>{v:.4f}</c:v></c:pt>' for i, v in enumerate(ci))
    lit = f'<c:numLit><c:formatCode>General</c:formatCode><c:ptCount val="{len(ci)}"/>{pts}</c:numLit>'
    xml = (f'<c:errBars xmlns:c="{ns}" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
           f'<c:errBarType val="both"/><c:errValType val="cust"/><c:noEndCap val="0"/><c:plus>{lit}</c:plus>'
           f'<c:minus>{lit}</c:minus><c:spPr><a:ln w="15875"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
           f'</a:ln></c:spPr></c:errBars>')  # fmt: skip
    before = ser.find(qn("c:cat"))
    before.addprevious(etree.fromstring(xml))


def grab(video: Path, at_s: float, out: Path) -> None:
    import subprocess

    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(at_s), "-i", str(video),
                    "-frames:v", "1", "-vf", "scale=1280:-1", str(out)], check=True)  # fmt: skip


def build(d: Deck, R: Results) -> None:
    from corridor_ai.reporting import evidence_story as story

    story.slides(d, R)


def save(d: Deck, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    d.p.core_properties.title = "İzmir Akıllı Koridor"
    d.p.core_properties.author = "FENG 497"
    d.p.save(str(path))
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--results", type=Path, default=AI_DIR / "reports" / "results_v2.0" / "results.json"
    )
    ap.add_argument("--embed", action="store_true")
    args = ap.parse_args()
    R = Results(args.results)
    for name, at_s in POSTERS.items():  # without the videos the committed posters stay
        if (VIDEO / name).exists():
            grab(VIDEO / name, at_s, FIG / f"poster_{Path(name).stem}.png")
    for embed in (False, True) if args.embed else (False,):
        d = Deck(embed)
        build(d, R)
        out = (
            LOCAL / "Izmir-Smart-Corridor_videolu.pptx"
            if embed
            else PRES / "Izmir-Smart-Corridor.pptx"
        )
        print("written", save(d, out))


if __name__ == "__main__":
    main()
