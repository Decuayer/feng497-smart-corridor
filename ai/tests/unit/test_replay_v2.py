"""The binary chunk format of the before/after recordings (read by dashboard/src/lib/replay.ts)."""

import gzip
import importlib
import struct

import pytest

from corridor_ai.reporting.replay_v2 import encode


def test_a_chunk_holds_every_second_as_arrays():
    raw = gzip.decompress(encode([[(1, 10.04, 20.0, 5.0), (300, 0.0, 7000.0, 0.0)], []]))
    assert struct.unpack_from("<H", raw) == (2,)
    assert struct.unpack_from("<6H", raw, 2) == (1, 300, 100, 0, 200, 65535)  # clipped, not wrapped
    assert raw[14:16] == bytes([18, 0])  # km/h
    assert raw[16:] == b"\x00\x00"  # an empty second


@pytest.mark.parametrize("module", ["replay_v2", "demo_data"])
def test_illustrations_never_use_a_held_out_seed(module, monkeypatch, capsys):
    mod = importlib.import_module(f"corridor_ai.reporting.{module}")
    for name in ("record", "greenwave", "replay"):
        if hasattr(mod, name):
            monkeypatch.setattr(mod, name, lambda *a: pytest.fail("a run was started"))
    with pytest.raises(SystemExit):
        mod.main([*(["greenwave"] if module == "demo_data" else []), "--seed", "1000"])
    assert "held out" in capsys.readouterr().err
