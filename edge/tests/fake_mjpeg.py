"""Fake camera server on localhost. The path selects the behaviour: /<mode>/<name>."""

import asyncio
import itertools
import time
from collections import Counter

BOUNDARY = b"myboundary"


class FakeMjpegServer:
    def __init__(self, preview: bytes, frames: list[bytes], interval_s: float = 0.02) -> None:
        self.preview, self.frames, self.interval_s = preview, frames, interval_s
        self.requests: Counter = Counter()
        self.user_agents: set[str] = set()
        self.open_max = 0
        self._next = itertools.count()  # a new connection must not show old pictures again
        self.down = False  # True = the whole server is out: no frames for anybody
        self._readers: list[asyncio.StreamReader] = []

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        self._server.close()

    def url(self, mode: str, name: str = "cam") -> str:
        return f"http://127.0.0.1:{self.port}/{mode}/{name}"

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = (await reader.readuntil(b"\r\n\r\n")).decode()
            await asyncio.sleep(0.01)  # let a hang-up on another socket arrive first
            alive = [r for r in self._readers if not r.at_eof() and not r.exception()]
            self._readers = [*alive, reader]
            self.open_max = max(self.open_max, len(self._readers))
            path = head.split(" ", 2)[1]
            self.requests[path] += 1
            for line in head.splitlines():
                if line.lower().startswith("user-agent:"):
                    self.user_agents.add(line.split(":", 1)[1].strip())
            await self._answer(path.split("/")[1], writer)
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()

    async def _answer(self, mode: str, writer: asyncio.StreamWriter) -> None:
        if mode.startswith("http_"):
            writer.write(f"HTTP/1.1 {mode[5:]} X\r\nContent-Length: 0\r\n\r\n".encode())
            return await writer.drain()
        if self.down:
            return await asyncio.sleep(30)
        if mode == "disabled":
            text = b"Channel is disabled. Check your configuration"
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n\r\n" + text)
            return await writer.drain()
        if mode in ("empty", "no_reply"):  # 200 without a body, at once or after a wait
            await asyncio.sleep(0.3 if mode == "no_reply" else 0)
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace; boundary=x\r\n\r\n"
            )
            return await writer.drain()
        if mode == "hang":
            return await asyncio.sleep(30)
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Type: multipart/x-mixed-replace; boundary="
            + BOUNDARY
            + b"\r\nConnection: close\r\n\r\n"
        )
        await writer.drain()
        if mode == "silent":
            return await asyncio.sleep(30)
        if mode == "garbage":
            for _ in range(500):
                writer.write(self.part(b"\xff\xd8\xff" + b"not a jpeg" * 20))
                await writer.drain()
                await asyncio.sleep(self.interval_s)
            return
        writer.write(self.part(self.preview))
        # close_after_<s>: a healthy stream that the server closes after <s> seconds, like the
        # session limit seen on the real server (2-3 min).
        close_at = (
            time.monotonic() + float(mode.removeprefix("close_after_"))
            if mode.startswith("close_after_")
            else None
        )
        for n in itertools.count():
            if close_at is not None and time.monotonic() >= close_at:
                return
            if self.down:
                return
            frame = self.frames[
                0 if mode in ("frozen", "stall") else next(self._next) % len(self.frames)
            ]
            writer.write(self.part(frame))
            await writer.drain()
            if mode == "stall":
                return await asyncio.sleep(30)
            if mode == "drop_after_n" and n == 5:
                return
            await asyncio.sleep(0.4 if mode == "slow" else self.interval_s)

    @staticmethod
    def part(jpeg: bytes) -> bytes:
        head = (
            f"Content-Type: image/jpeg\r\nTimestamp: 11.12.2026 16:40:42\r\n"
            f"Content-Length: {len(jpeg)}\r\n\r\n"
        )
        return b"--" + BOUNDARY + b"\r\n" + head.encode() + jpeg + b"\r\n"
