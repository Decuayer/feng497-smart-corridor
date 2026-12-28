"""Word files for the FENG 497 report, from Markdown.

    python -m corridor_ai.reporting.evidence_docx

* docs/delivery/report_results.docx: methodology, results, discussion and limitations. The prose is
  docs/delivery/report_results.md; `{{scenario|strategy|metric}}` and `{{scenario|strategy|metric|base}}`
  are filled from results.json, `<!-- include FILE # HEADING -->` copies a section of a generated report.
* presentation/tables.docx: every table of the results and validation reports, ready to paste.
"""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from corridor_ai.common.paths import AI_DIR, REPO_ROOT
from corridor_ai.reporting.evidence_deck import Results

SOURCE = REPO_ROOT / "docs" / "delivery" / "report_results.md"
RUN = re.compile(r"\*\*(.+?)\*\*|`(.+?)`|\*(?!\s)(.+?)\*|\[([^\]]+)\]\([^)]*\)")


def section(path: Path, heading: str) -> str:
    """Text below a heading, up to the next heading of the same or a higher level."""
    out, level = [], 0
    for line in path.read_text("utf-8").splitlines():
        m = re.match(r"(#+) (.*)", line)
        if m and level and len(m[1]) <= level:
            break
        if level:
            out.append(line)
        elif m and m[2].strip() == heading:
            level = len(m[1])
    if not level:
        raise ValueError(f"{path.name} has no section {heading!r}")
    return re.sub(r"!\[([^\]]*)\]\((?!/)", lambda k: f"![{k[1]}]({path.parent}/", "\n".join(out))


def fill(text: str, R: Results) -> str:
    def include(m):
        return section(REPO_ROOT / m[1].strip(), m[2].strip())

    def value(m):
        k = m[1].split("|")
        scen, metric, base = k[0], k[2], (k[3] if len(k) > 3 else None)
        st = k[1].replace("&", "|")  # street works: s1_acyclic&street_package
        if base:
            v = R.vs(scen, st, metric, base)
            clear = {"better": "clear", "worse": "clearly worse"}.get(v["verdict"], "not clear")
            return f"{v['pct']:+.1f} % ± {v['pct_ci95']:.1f} ({clear})".replace("-", "−")
        v = R.row(scen, st, metric)
        d = 0 if abs(v["mean"]) >= 100 else 1
        return f"{v['mean']:,.{d}f} ± {v['ci95']:,.{d}f}"

    text = re.sub(r"<!-- include (.+?) # (.+?) -->", include, text)
    text = re.sub(r"\{\{([^{}]+\|[^{}]+)\}\}", value, text)
    meta = {"runs": f"{R.meta['runs']:,}", "seeds": f"{R.meta['seeds'][0]}–{R.meta['seeds'][-1]}",
            "n_seeds": str(len(R.meta["seeds"])), "twin": R.twin, "critical": f"{R.meta['critical_vehicles']:,}"}  # fmt: skip
    return re.sub(r"\{\{(\w+)\}\}", lambda m: meta[m[1]], text)


class Writer:
    def __init__(self, landscape: bool = False) -> None:
        self.d = Document()
        s = self.d.sections[0]
        s.page_width, s.page_height = (Cm(29.7), Cm(21)) if landscape else (Cm(21), Cm(29.7))
        self.width = s.page_width.cm - 4.6
        s.left_margin = s.right_margin = Cm(2.3)
        st = self.d.styles["Normal"]
        st.font.name, st.font.size = "Calibri", Pt(11)
        for i in range(1, 5):
            h = self.d.styles[f"Heading {i}"]
            h.font.name, h.font.color.rgb = "Calibri", RGBColor(0x17, 0x35, 0x3B)
            h.element.rPr.rFonts.set(qn("w:asciiTheme"), "minorHAnsi")

    def runs(self, p, text: str, size: float | None = None) -> None:
        pos = 0
        for m in [*RUN.finditer(text), None]:
            plain = text[pos : m.start()] if m else text[pos:]
            for part, kind in (
                (plain, ""),
                (next((g for g in m.groups() if g), "") if m else "", m.lastindex if m else 0),
            ):
                if part:
                    r = p.add_run(re.sub(r"[*`]", "", part) if kind else part)
                    r.bold, r.italic = kind == 1 or None, kind == 3 or None
                    if size:
                        r.font.size = Pt(size)
            pos = m.end() if m else pos

    def table(self, rows: list[list[str]]) -> None:
        cols = max(len(r) for r in rows)
        t = self.d.add_table(rows=len(rows), cols=cols, style="Light Grid Accent 1")
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        need = [
            min(max(max(len(r[j]) if j < len(r) else 0 for r in rows), 7), 34) for j in range(cols)
        ]
        for j, n in enumerate(need):
            for c in t.columns[j].cells:
                c.width = Cm(self.width * n / sum(need))
        size = 9.5 if cols <= 5 else 8 if cols <= 8 else 7
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                c = t.cell(i, j)
                self.runs(c.paragraphs[0], val, size)
                c.paragraphs[0].paragraph_format.space_after = Pt(1)
                if i == 0:
                    for r in c.paragraphs[0].runs:
                        r.bold = True
        head = t.rows[0]._tr.get_or_add_trPr()  # repeat the header on every page
        el = OxmlElement("w:tblHeader")
        el.set(qn("w:val"), "true")
        head.append(el)
        self.d.add_paragraph()

    def markdown(self, text: str, root: Path = REPO_ROOT) -> None:
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        lines, i = text.splitlines(), 0
        special = re.compile(r"\s*(#+ |\||!\[|[-*] |\d+\. |$)")
        while i < len(lines):
            ln = lines[i]
            if m := re.match(r"(#+) (.*)", ln):
                self.d.add_heading(
                    re.sub(r"[*`]", "", m[2]), min(len(m[1]) - 1, 4) if len(m[1]) > 1 else 0
                )
            elif ln.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                        rows.append(cells)
                    i += 1
                self.table(rows)
                continue
            elif m := re.match(r"!\[([^\]]*)\]\(([^)]+)\)", ln):
                path = Path(m[2]) if m[2].startswith("/") else root / m[2]
                self.d.add_picture(str(path), width=Cm(16))
            elif m := re.match(r"\s*([-*]|\d+\.) (.*)", ln):
                body = m[2]
                while i + 1 < len(lines) and not special.match(lines[i + 1]):
                    i += 1
                    body += " " + lines[i].strip()
                self.runs(
                    self.d.add_paragraph(style="List Bullet" if m[1] in "-*" else "List Number"),
                    body,
                )
            elif ln.strip():
                body = ln.strip()
                while i + 1 < len(lines) and not special.match(lines[i + 1]):
                    i += 1
                    body += " " + lines[i].strip()
                self.runs(self.d.add_paragraph(), body)
            i += 1

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.d.save(str(path))
        return path


def tables_only(path: Path) -> str:
    """Headings that hold a table, with their tables."""
    out, head = [], ""
    for line in path.read_text("utf-8").splitlines():
        if line.startswith("#"):
            head = line
        elif line.startswith("|"):
            if head:
                out += ["", "#" + head, ""]
                head = ""
            out.append(line)
        elif out and out[-1].startswith("|"):
            out.append("")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--results", type=Path, default=AI_DIR / "reports" / "results_v2.0" / "results.json"
    )
    ap.add_argument(
        "--validation", type=Path, default=REPO_ROOT / "simulation" / "validation" / "REPORT_v2.md"
    )
    args = ap.parse_args()
    R = Results(args.results)
    w = Writer()
    w.markdown(fill(SOURCE.read_text("utf-8"), R))
    print("written", w.save(REPO_ROOT / "docs" / "delivery" / "report_results.docx"))
    w = Writer(landscape=True)
    w.markdown("# Tables of the evaluation\n\nAll values: SUMO simulation, not field results.\n")
    final = AI_DIR / "reports" / "results_v3.0" / "REPORT.md"
    w.markdown("## Results v3.0 (final evaluation)\n" + tables_only(final))
    w.markdown(
        f"## Results v2.0 ({R.twin}, evening overload)\n"
        + tables_only(args.results.parent / "REPORT.md")
    )
    w.markdown("## Validation of the twin\n" + tables_only(args.validation))
    print("written", w.save(REPO_ROOT / "presentation" / "tables.docx"))


if __name__ == "__main__":
    main()
