import pytest
from conftest import make_jpeg

from corridor_edge.stream.mjpeg import (
    RESYNC_BYTES,
    MjpegParser,
    boundary_from_content_type,
    jpeg_end,
)

A, B, C = (make_jpeg(0, seed=i) for i in range(3))


def part(jpeg: bytes, length: int | None = -1, boundary: bytes = b"frame") -> bytes:
    head = b"--" + boundary + b"\r\nContent-Type: image/jpeg\r\n"
    if length is not None:
        head += f"Content-Length: {len(jpeg) if length < 0 else length}\r\n".encode()
    return head + b"\r\n" + jpeg + b"\r\n"


def parse(data: bytes, chunk: int = 4096, **kwargs) -> tuple[list[bytes], MjpegParser]:
    parser = MjpegParser(kwargs.pop("boundary", b"frame"), **kwargs)
    out = []
    for i in range(0, len(data), chunk):
        out += [p.jpeg for p in parser.feed(data[i : i + chunk])]
    return out, parser


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("multipart/x-mixed-replace; boundary=myboundary", b"myboundary"),
        ('multipart/x-mixed-replace;boundary="--frame"', b"frame"),
        ("image/jpeg", None),
        (None, None),
    ],
)
def test_boundary_from_content_type(header, expected):
    assert boundary_from_content_type(header) == expected


@pytest.mark.parametrize("chunk", [1, 7, 1000, 10**6])
@pytest.mark.parametrize("length", [-1, None])
def test_parts_split_anywhere(chunk, length):
    data = part(A, length) + part(B, length) + part(C, length) + b"--frame\r\n"
    frames, parser = parse(data, chunk)
    assert frames == [A, B, C]
    assert (parser.broken, parser.oversized) == (0, 0)


def test_part_headers_are_kept():
    parser = MjpegParser(b"frame")
    data = b"--frame\r\nTimestamp: 11.12.2026 16:40:42\r\nContent-Length: %d\r\n\r\n" % len(A)
    (got,) = parser.feed(data + A)
    assert got.headers["timestamp"] == "11.12.2026 16:40:42"


def test_part_without_any_header():
    assert parse(b"--frame\r\n\r\n" + A + b"\r\n" + part(B))[0] == [A, B]


@pytest.mark.parametrize("chunk", [100, 10**6])
def test_wrong_boundary_falls_back_to_jpeg_markers(chunk):
    sent = [A, B, C] * (RESYNC_BYTES // len(A) + 1)
    frames, parser = parse(b"".join(part(f, boundary=b"other") for f in sent), chunk)
    assert parser.scanning
    assert frames == sent


def test_no_boundary_at_all():
    assert parse(b"junk" + A + b"junk" + B, 50, boundary=None)[0] == [A, B]


def test_truncated_jpeg_is_dropped_when_scanning():
    frames, parser = parse(A[: len(A) // 2] + B, 50, boundary=None)
    assert frames == [B]
    assert parser.broken == 1


def test_length_longer_than_the_part_recovers_at_the_next_boundary():
    frames, parser = parse(part(A, length=len(A) + 500) + part(B) + part(C))
    assert frames == [B, C]
    assert parser.broken == 1


@pytest.mark.parametrize("chunk", [64, 10**6])
@pytest.mark.parametrize("length", [-1, None])
def test_oversized_part_is_skipped(chunk, length):
    limit = len(A) + 500
    huge = b"\xff\xd8\xff" + b"x" * (3 * limit)
    frames, parser = parse(
        part(A, length) + part(huge, length) + part(B, length) + b"--frame",
        chunk,
        max_part_bytes=limit,
    )
    assert frames == [A, B]
    assert parser.oversized >= 1


def test_buffer_stays_bounded_on_garbage():
    parser = MjpegParser(None, max_part_bytes=10_000)
    for _ in range(200):
        assert list(parser.feed(b"\xff\xd8\xff\xe0\x00\x10" + b"\xff\x00" * 500)) == []
        assert len(parser._buf) < 20_000


def test_jpeg_end_ignores_the_end_marker_of_an_embedded_thumbnail():
    segment = b"\xff\xe1" + (len(B) + 2).to_bytes(2, "big") + B
    with_thumbnail = A[:2] + segment + A[2:]
    assert jpeg_end(with_thumbnail + b"tail", 0) == ("complete", len(with_thumbnail))
