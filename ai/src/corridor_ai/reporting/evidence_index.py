"""presentation/EVIDENCE.md from presentation/evidence.yaml.

    python -m corridor_ai.reporting.evidence_index [--check]

Fails when a file of a `ready` item is missing, so the list never promises what is not there.
`--check` skips built and local files (CI has none of them) and compares EVIDENCE.md."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import yaml

from corridor_ai.common.paths import REPO_ROOT

INDEX = REPO_ROOT / "presentation" / "evidence.yaml"
OUT = REPO_ROOT / "presentation" / "EVIDENCE.md"
KINDS = {"videos": "Videolar", "figures": "Grafikler", "documents": "Belgeler"}
WHERE = {
    "git": "depoda",
    "built": "`make evidence` üretir",
    "local": "yalnız bu bilgisayarda, `_local/evidence/`",
}


def problems(index: dict[str, list[dict[str, Any]]], root: Path, only_git: bool) -> list[str]:
    out, seen = [], set()
    for kind in KINDS:
        for x in index[kind]:
            if x["id"] in seen:
                out.append(f"{x['id']}: used twice")
            seen.add(x["id"])
            if x["status"] == "open":
                if not x.get("missing"):
                    out.append(f"{x['id']}: open without a reason")
                continue
            if not x.get("file") or not x.get("source"):
                out.append(f"{x['id']}: needs a file and a source")
            elif (x["where"] == "git" or not only_git) and not (root / x["file"]).is_file():
                out.append(f"{x['id']}: {x['file']} is missing")
    return out


def render(index: dict[str, list[dict[str, Any]]]) -> str:
    items = [x for k in KINDS for x in index[k]]
    ready = sum(x["status"] == "ready" for x in items)
    lines = [
        "# Kanıt dizini",
        "",
        "`evidence.yaml` dosyasından üretilir (`make evidence`); elle değiştirmeyin.",
        "",
        f"Hazır: {ready} / {len(items)}. Hiçbir sonuç sahada, gerçek bir ışıkta ölçülmedi.",
    ]
    for kind, title in KINDS.items():
        head = "| No | Ne gösteriyor | Dosya | Kaynak | Kullanıldığı yer |"
        lines += ["", f"## {title}", "", head, "|---|---|---|---|---|"]
        for x in index[kind]:
            file = f"`{x['file']}` ({WHERE[x['where']]})" if x["status"] == "ready" else (
                f"**yok:** {x['missing']}")  # fmt: skip
            lines.append(
                f"| {x['id']} | {x['claim']} | {file} | {x['source']} | {x.get('used', '–')} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    index = yaml.safe_load(INDEX.read_text("utf-8"))
    bad = problems(index, REPO_ROOT, only_git=args.check)
    text = render(index)
    if args.check:
        if not OUT.is_file() or OUT.read_text("utf-8") != text:
            bad.append("EVIDENCE.md is out of date: make evidence")
    else:
        OUT.write_text(text, "utf-8")
    print("\n".join(bad) or f"evidence index ok ({OUT.relative_to(REPO_ROOT)})")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
