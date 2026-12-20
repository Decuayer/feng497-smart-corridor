import asyncio
import json
import time
from collections.abc import Callable

from fastapi import WebSocket


class WSManager:
    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.on_sent: Callable[[float], None] | None = None  # milliseconds of one fan-out

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, event_type: str, data: dict) -> None:
        if not self.clients:
            return
        began = time.perf_counter()
        msg = json.dumps({"type": event_type, "data": data})
        results = await asyncio.gather(
            *(c.send_text(msg) for c in list(self.clients)), return_exceptions=True
        )
        for client, res in zip(list(self.clients), results, strict=True):
            if isinstance(res, Exception):
                self.clients.discard(client)
        if self.on_sent:
            self.on_sent(1000 * (time.perf_counter() - began))
