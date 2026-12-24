"""scripts/check_numbers.py finds a stale number and accepts a traced one."""

import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_numbers.py"
spec = importlib.util.spec_from_file_location("check_numbers", SCRIPT)
C = importlib.util.module_from_spec(spec)
spec.loader.exec_module(C)


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Gecikme −%24 azaldı", [(1, "24", "%")]),
        ("changes by −23.9 % ± 3.5 %", [(1, "23.9", "%"), (1, "3.5", "%")]),
        ("1.872 koşuda 0 ihlal", [(1, "1.872", "koşuda")]),
        ("583 s yerine 318 s", [(1, "583", "s"), (1, "318", "s")]),
        ("`make demo` 3 s\n```\n9 s\n```", [(1, "3", "s")]),
        ("tohum 1000–1011, PR 41", []),
    ],
)
def test_tokens(text, want):
    assert C.tokens(text) == want


def test_thousands_and_decimals():
    assert C.parse("1,872") == (1872, 0) and C.parse("2.150") == (2150, 0)
    assert C.parse("23,9") == (23.9, 1)


def test_a_stale_number_fails_and_a_traced_one_passes(tmp_path):
    (tmp_path / "r.json").write_text(json.dumps({"am": {"b1": -8.63}, "share": 0.711}))
    cfg = {"sources": {"r": "r.json"}, "values": ["r:am/b1"], "shares": ["r:share"],
           "constants": [{"n": 60, "unit": "s", "why": "limit"}],
           "documents": ["a.md"]}  # fmt: skip
    doc = tmp_path / "a.md"
    doc.write_text("B1: −%8,6 (yaklaşık %9), recall 71 %, yeşil en çok 60 s")
    assert C.check(cfg, tmp_path) == ([], 4)
    doc.write_text("ok\nB1: −%8,7")
    errors, _ = C.check(cfg, tmp_path)
    assert errors == ["a.md:2: 8,7 % is in no result file"]
