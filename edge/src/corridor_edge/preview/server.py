"""http://127.0.0.1:8090: annotated mosaic, health table and /health JSON.

A tiny HTTP/1.0 server on asyncio (standard library only): GET requests, one answer per
connection. It binds to 127.0.0.1 only: the pictures show people and number plates.
"""

import asyncio
import html
import json
import logging
import math

import cv2
import numpy as np
from pydantic import BaseModel, ConfigDict, Field

log = logging.getLogger("corridor_edge.preview")

HOST = "127.0.0.1"


class PreviewSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    port: int = Field(8090, ge=1024, le=65535)  # 6006 is TensorBoard's
    tile_width: int = Field(480, ge=160, le=1920)
    refresh_s: float = Field(2.0, gt=0)


def mosaic(tiles: list[np.ndarray], tile_width: int) -> np.ndarray:
    """Pictures side by side, same width, 16:10 cells; an empty grey picture when none."""
    cell_h = tile_width * 10 // 16
    if not tiles:
        blank = np.full((cell_h, tile_width, 3), 60, np.uint8)
        cv2.putText(blank, "no picture yet", (20, cell_h // 2), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (220, 220, 220), 2, cv2.LINE_AA)  # fmt: skip
        return blank
    cols = math.ceil(math.sqrt(len(tiles)))
    rows = math.ceil(len(tiles) / cols)
    out = np.zeros((rows * cell_h, cols * tile_width, 3), np.uint8)
    for k, tile in enumerate(tiles):
        r, c = divmod(k, cols)
        out[r * cell_h : (r + 1) * cell_h, c * tile_width : (c + 1) * tile_width] = cv2.resize(
            tile, (tile_width, cell_h)
        )
    return out


class Preview:
    def __init__(self, pipeline, settings: PreviewSettings) -> None:
        self.pipeline, self.settings = pipeline, settings
        self.server: asyncio.base_events.Server | None = None
        self.requests = 0

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._handle, HOST, self.settings.port)
        log.info("preview on http://%s:%d", HOST, self.port)

    @property
    def port(self) -> int:
        return self.server.sockets[0].getsockname()[1] if self.server else self.settings.port

    async def stop(self) -> None:
        if self.server:
            self.server.close()
            await self.server.wait_closed()

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await asyncio.wait_for(reader.readline(), 5)
            while (await asyncio.wait_for(reader.readline(), 5)) not in (b"\r\n", b"\n", b""):
                pass  # headers are not needed
            parts = line.decode("latin-1").split()
            self.requests += 1
            if len(parts) < 2 or parts[0] != "GET":
                status, kind, body = "405 Method Not Allowed", "text/plain", b"GET only\n"
            else:
                status, kind, body = await self._route(parts[1])
            writer.write(
                f"HTTP/1.0 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
                "Cache-Control: no-store\r\nConnection: close\r\n\r\n".encode() + body
            )
            await writer.drain()
        except (asyncio.TimeoutError, ConnectionError):
            pass
        except Exception:
            log.exception("preview request failed")
        finally:
            writer.close()

    async def _route(self, path: str) -> tuple[str, str, bytes]:
        path = path.split("?")[0]
        if path == "/health":
            body = json.dumps(self.pipeline.health_report(), indent=2, ensure_ascii=False)
            return "200 OK", "application/json; charset=utf-8", body.encode()
        if path == "/mosaic.jpg":
            tiles = self.pipeline.annotated_latest()
            image = await asyncio.to_thread(mosaic, tiles, self.settings.tile_width)
            ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
            return "200 OK", "image/jpeg", jpeg.tobytes()
        if path == "/":
            return "200 OK", "text/html; charset=utf-8", self.page().encode()
        return "404 Not Found", "text/plain", b"not found\n"

    def page(self) -> str:
        report = self.pipeline.health_report()
        rows = "".join(
            "<tr>"
            + "".join(f"<td>{html.escape(str(c.get(k, '')))}</td>" for k in COLUMNS)
            + "</tr>"
            for c in report["cameras"]
        )
        head = "".join(f"<th>{k}</th>" for k in COLUMNS)
        info = html.escape(
            f"analysed {report['analysed']} | inference p50 {report['inference_ms_p50']} ms, "
            f"p95 {report['inference_ms_p95']} ms | stopped by guard: {report['stopped_by_guard']}"
        )
        return PAGE.format(refresh=self.settings.refresh_s, head=head, rows=rows, info=info)


COLUMNS = [
    "camera_id",
    "state",
    "reason",
    "fps",
    "frame_age_s",
    "availability",
    "analysed",
    "lanes",
]
PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="refresh" content="{refresh}"><title>corridor_edge preview</title>
<style>body{{font:14px sans-serif;margin:16px;background:#111;color:#eee}}
table{{border-collapse:collapse;margin:8px 0}}td,th{{border:1px solid #444;padding:3px 8px}}
img{{max-width:100%}}</style></head><body>
<h3>corridor_edge preview (local only, developer tool)</h3><p>{info}</p>
<table><tr>{head}</tr>{rows}</table><img src="/mosaic.jpg" alt="mosaic">
<p><a href="/health" style="color:#8cf">/health</a></p></body></html>"""
