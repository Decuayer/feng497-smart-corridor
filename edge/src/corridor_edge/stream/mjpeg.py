"""Incremental parser for MJPEG over HTTP (multipart/x-mixed-replace). No I/O.

It uses Content-Length when the part has one, otherwise the next boundary. When the stream
does not follow its own boundary it scans for JPEG start and end markers instead.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field

SOI = b"\xff\xd8"
MAX_HEADER_BYTES = 16 * 1024
# Without a boundary in this many bytes the multipart framing is considered broken.
RESYNC_BYTES = 64 * 1024


@dataclass(frozen=True)
class Part:
    jpeg: bytes
    headers: dict[str, str] = field(default_factory=dict)  # lower-case names


def boundary_from_content_type(content_type: str | None) -> bytes | None:
    for item in (content_type or "").split(";")[1:]:
        key, _, value = item.strip().partition("=")
        if key.strip().lower() == "boundary":
            # Some servers put the leading dashes into the parameter, some do not.
            token = value.strip().strip('"').lstrip("-")
            return token.encode("latin-1", "replace") or None
    return None


def jpeg_end(buf: bytes | bytearray, start: int) -> tuple[str, int]:
    """Walk the JPEG at `start`. Returns ("complete", end), ("partial", 0) or ("broken", at).

    Walking the segments is needed because an embedded EXIF thumbnail has its own end marker.
    """
    i, n = start + 2, len(buf)
    while True:
        if i + 1 >= n:
            return "partial", 0
        if buf[i] != 0xFF:
            return "broken", i
        marker = buf[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
        elif marker == 0xD9:
            return "complete", i + 2
        elif marker == 0xD8:  # the next image starts: this one was cut off
            return "broken", i
        elif marker == 0x01 or 0xD0 <= marker <= 0xD7:
            i += 2
        else:
            if i + 3 >= n:
                return "partial", 0
            i += 2 + int.from_bytes(buf[i + 2 : i + 4], "big")
            if marker == 0xDA:  # entropy-coded data runs until the next real marker
                while True:
                    i = buf.find(b"\xff", i)
                    if i < 0 or i + 1 >= n:
                        return "partial", 0
                    if buf[i + 1] == 0x00 or 0xD0 <= buf[i + 1] <= 0xD7:
                        i += 2
                    else:
                        break


class MjpegParser:
    def __init__(self, boundary: bytes | None, max_part_bytes: int = 5_000_000) -> None:
        self.max_part_bytes = max_part_bytes
        self.oversized = 0
        self.broken = 0
        self._delimiter = b"--" + boundary if boundary else None
        self._buf = bytearray()
        self._skip = 0  # bytes of an oversized part still to throw away

    @property
    def scanning(self) -> bool:
        """True when the parser looks for JPEG markers instead of multipart boundaries."""
        return self._delimiter is None

    def feed(self, data: bytes) -> Iterator[Part]:
        if self._skip:
            dropped = min(self._skip, len(data))
            self._skip -= dropped
            data = data[dropped:]
        self._buf += data
        while True:
            if self._delimiter is not None:
                part, more = self._next_multipart()
            else:
                part, more = self._next_scan()
            if part:
                yield part
            if not more:
                return

    # Both return (part or None, whether the buffer may hold more).

    def _next_multipart(self) -> tuple[Part | None, bool]:
        buf = self._buf
        at = buf.find(self._delimiter)
        if at < 0:
            if len(buf) > RESYNC_BYTES:
                self._delimiter = None
                return None, True
            return None, False
        line_end = buf.find(b"\n", at)
        if line_end < 0:
            return None, False
        head_end, body = self._header_end(line_end)
        if head_end < 0:
            if len(buf) - line_end > MAX_HEADER_BYTES:  # no blank line: not multipart
                self._delimiter = None
                return None, True
            return None, False
        headers = self._headers(bytes(buf[line_end + 1 : head_end]))
        length = headers.get("content-length", "")
        if length.isdecimal() and int(length) > 0:
            return self._sized_part(body, int(length), headers)
        return self._unsized_part(body, headers)

    def _header_end(self, line_end: int) -> tuple[int, int]:
        """(end of the header block, start of the body), or (-1, -1)."""
        # Starting at the delimiter's own line break also covers a part without headers.
        start = line_end - 1 if self._buf[line_end - 1 : line_end] == b"\r" else line_end
        found = [
            (at, at + len(sep))
            for sep in (b"\r\n\r\n", b"\n\n")
            if (at := self._buf.find(sep, start)) >= 0
        ]
        return min(found, default=(-1, -1))

    @staticmethod
    def _headers(block: bytes) -> dict[str, str]:
        out = {}
        for line in block.decode("latin-1").splitlines():
            key, sep, value = line.partition(":")
            if sep:
                out[key.strip().lower()] = value.strip()
        return out

    def _sized_part(self, body: int, length: int, headers: dict) -> tuple[Part | None, bool]:
        buf = self._buf
        if length > self.max_part_bytes:
            self.oversized += 1
            self._skip = max(0, body + length - len(buf))
            del buf[: body + length]
            return None, bool(buf)
        if len(buf) < body + length:
            return None, False
        payload = bytes(buf[body : body + length])
        if self._delimiter in payload:  # the length was too long: trust the boundary
            self.broken += 1
            del buf[: body + payload.index(self._delimiter)]
            return None, True
        del buf[: body + length]
        return self._checked(payload, headers), True

    def _unsized_part(self, body: int, headers: dict) -> tuple[Part | None, bool]:
        buf = self._buf
        end = buf.find(self._delimiter, body)
        if end < 0:
            if len(buf) - body > self.max_part_bytes:
                self.oversized += 1
                # Keep a tail: the next delimiter may be half received.
                del buf[: len(buf) - len(self._delimiter)]
            return None, False
        payload = bytes(buf[body:end])
        del buf[:end]
        if len(payload) > self.max_part_bytes:
            self.oversized += 1
            return None, True
        return self._checked(payload.removesuffix(b"\r\n"), headers), True

    def _checked(self, payload: bytes, headers: dict) -> Part | None:
        if not payload.startswith(SOI):
            self.broken += 1
            return None
        return Part(payload, headers)

    def _next_scan(self) -> tuple[Part | None, bool]:
        buf = self._buf
        start = buf.find(SOI + b"\xff")
        if start < 0:
            del buf[: max(0, len(buf) - 2)]
            return None, False
        del buf[:start]
        state, at = jpeg_end(buf, 0)
        if state == "complete":
            part = Part(bytes(buf[:at]))
            del buf[:at]
            return part, True
        if state == "broken":
            self.broken += 1
            del buf[:at]
            return None, True
        if len(buf) > self.max_part_bytes:
            self.oversized += 1
            del buf[:2]
            return None, True
        return None, False
