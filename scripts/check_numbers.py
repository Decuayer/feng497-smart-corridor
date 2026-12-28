#!/usr/bin/env python3
"""Compare the numbers in the presentation texts with the result files; exit 1 on a mismatch.

    python scripts/check_numbers.py [--show]

presentation/numbers.yaml names the documents, the values they may quote (a path into a result file)
and the constants (targets, limits, settings) with a reason. Every number with a unit in a document
must be one of them, rounded to the decimals that the document shows. A number that nobody can trace
is an error, not a warning. The sign is not compared: texts write both "-24 %" and "24 % less".
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "presentation" / "numbers.yaml"
UNIT = (
    r"(?:%|ms|dk|min|km/sa|km/h|km|s|m|sn|saniye|dakika|saat|veh/h|araç/saat|araç-saat|veh-h"
    r"|araç|vehicles|runs|koşu\w*|g/km|kare)"
)
NUMBER = r"\d{1,3}(?:[.,\u2009 ]\d{3})+(?![\d])|\d+(?:[.,]\d+)?"
TOKEN = re.compile(rf"%\s?[−+-]?({NUMBER})|(?<![\w.,/:-])[−+-]?({NUMBER})\s?({UNIT})(?!\w)")


def parse(text: str) -> tuple[float, int]:
    """("23,9") -> (23.9, 1): value and decimals. 1,872 and 2.150 are thousands."""
    text = re.sub(r"[\u2009 ]", "", text)
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", text):
        return float(re.sub(r"[.,]", "", text)), 0
    text = text.replace(",", ".")
    return float(text), len(text.partition(".")[2])


def tokens(text: str) -> list[tuple[int, str, str]]:
    """(line, number, unit) of every number with a unit, outside code blocks and links."""
    out, code = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            code = not code
            continue
        if code:
            continue
        line = re.sub(r"`[^`]*`|\]\([^)]*\)", " ", line)
        for m in TOKEN.finditer(line):
            out.append((n, m[1] or m[2], "%" if m[1] else m[3]))
    return out


def lookup(sources: dict[str, dict], path: str) -> float:
    name, _, rest = path.partition(":")
    node = sources[name]
    for key in rest.split("/"):
        node = node[int(key)] if isinstance(node, list) else node[key]
    return float(node)


def matches(number: str, value: float) -> bool:
    x, digits = parse(number)
    return abs(abs(value) - x) <= 0.5 * 10**-digits + 1e-9


def document_text(path: Path) -> str:
    """Markdown as it is; of a deck or a Word file the paragraphs, one per line."""
    if path.suffix not in (".pptx", ".docx"):
        return path.read_text("utf-8")
    want = r"ppt/(?:slides|notesSlides)/\w+\.xml|word/document\.xml"
    with zipfile.ZipFile(path) as z:
        xml = "\n".join(z.read(n).decode("utf-8") for n in sorted(z.namelist())
                        if re.fullmatch(want, n))  # fmt: skip
    lines = []
    for paragraph in re.split(r"</(?:a|w):p>", xml):
        lines.append("".join(re.findall(r"<(?:a|w):t(?: [^>]*)?>([^<]*)<", paragraph)))
    return "\n".join(lines)


def check(cfg: dict, root: Path = ROOT) -> tuple[list[str], int]:
    sources = {k: json.loads((root / v).read_text("utf-8")) for k, v in cfg["sources"].items()}
    values = {p: lookup(sources, p) * scale for scale, paths in
              ((1.0, cfg["values"]), (100.0, cfg.get("shares", []))) for p in paths}  # fmt: skip
    constants = {(str(c["n"]), c["unit"]) for c in cfg["constants"]}
    errors, seen = [], 0
    for name in cfg["documents"]:
        for line, number, unit in tokens(document_text(root / name)):
            seen += 1
            plain = f"{parse(number)[0]:g}"
            if (plain, unit) in constants or (plain, "*") in constants:
                continue
            if not any(matches(number, v) for v in values.values()):
                errors.append(f"{name}:{line}: {number} {unit} is in no result file")
    return errors, seen


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--show", action="store_true", help="print the value behind every path")
    args = ap.parse_args(argv)
    cfg = yaml.safe_load(CONFIG.read_text("utf-8"))
    if args.show:
        sources = {k: json.loads((ROOT / v).read_text("utf-8")) for k, v in cfg["sources"].items()}
        for p in cfg["values"] + cfg.get("shares", []):
            print(f"{lookup(sources, p):12.4g}  {p}")
    errors, seen = check(cfg)
    print("\n".join(errors) or f"ok: {seen} numbers in {len(cfg['documents'])} documents traced")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
