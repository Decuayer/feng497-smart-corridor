"""The binary chunk format of the before/after recordings (read by dashboard/src/lib/replay.ts)."""

import gzip
import struct

from corridor_ai.reporting.replay_v2 import encode


def test_a_chunk_holds_every_second_as_arrays():
    raw = gzip.decompress(encode([[(1, 10.04, 20.0, 5.0), (300, 0.0, 7000.0, 0.0)], []]))
    assert struct.unpack_from("<H", raw) == (2,)
    assert struct.unpack_from("<6H", raw, 2) == (1, 300, 100, 0, 200, 65535)  # clipped, not wrapped
    assert raw[14:16] == bytes([18, 0])  # km/h
    assert raw[16:] == b"\x00\x00"  # an empty second
