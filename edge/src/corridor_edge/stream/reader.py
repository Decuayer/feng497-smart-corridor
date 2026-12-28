"""MJPEG over HTTP with separate timeouts (cv2.VideoCapture can hang forever)."""

import asyncio
import ssl
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field

from corridor_edge import __version__

from .mjpeg import MjpegParser, Part, boundary_from_content_type

USER_AGENT = (
    f"izmir-smart-corridor-edge/{__version__} "
    "(+https://github.com/Decuayer/feng497-smart-corridor)"
)


class StreamSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    connect_timeout_s: float = Field(5.0, gt=0)
    # An unreachable camera gets an empty reply after about 15 s (seen on one camera); a server in
    # trouble closes at once. Wait for the former instead of hanging up on the server.
    response_timeout_s: float = Field(20.0, gt=0, description="until the response headers")
    slow_reply_s: float = Field(10.0, gt=0, description="empty reply after this = camera's fault")
    first_frame_timeout_s: float = Field(8.0, gt=0, description="headers until first frame")
    inter_frame_timeout_s: float = Field(10.0, gt=0)
    max_part_bytes: int = Field(5_000_000, gt=0)
    user_agent: str = Field(USER_AGENT, min_length=1)


class StreamTimeout(Exception):
    """`stage` is connect, response, first_frame or inter_frame."""

    def __init__(self, stage: str) -> None:
        super().__init__(stage)
        self.stage = stage


@dataclass
class OpenStream:
    status_code: int
    content_type: str | None
    _response: httpx.Response
    _settings: StreamSettings
    parser: MjpegParser = field(init=False)
    bytes_received: int = 0
    head: bytes = b""  # first bytes of the body: a broken camera may answer with text

    def __post_init__(self) -> None:
        boundary = boundary_from_content_type(self.content_type)
        self.parser = MjpegParser(boundary, self._settings.max_part_bytes)

    async def parts(self) -> AsyncIterator[Part]:
        """Parts as they arrive; returns when the server closes. Raises StreamTimeout."""
        chunks = self._response.aiter_bytes().__aiter__()
        stage, limit = "first_frame", self._settings.first_frame_timeout_s
        deadline = time.monotonic() + limit
        while True:
            try:
                remaining = max(0.0, deadline - time.monotonic())
                chunk = await asyncio.wait_for(chunks.__anext__(), remaining)
            except StopAsyncIteration:
                return
            except (asyncio.TimeoutError, httpx.ReadTimeout):
                raise StreamTimeout(stage) from None
            self.bytes_received += len(chunk)
            if len(self.head) < 200:
                self.head = (self.head + chunk)[:200]
            for part in self.parser.feed(chunk):
                yield part
                stage, limit = "inter_frame", self._settings.inter_frame_timeout_s
                deadline = time.monotonic() + limit  # the consumer's own time does not count


def tls_context() -> ssl.SSLContext:
    """Full verification, plus the intermediate certificate that the camera server forgets to
    send. Browsers and curl on macOS download it themselves; Python does not."""
    context = httpx.create_ssl_context()
    for certificate in sorted((Path(__file__).parent / "certs").glob("*.crt")):
        context.load_verify_locations(cafile=certificate)
    return context


def make_client(settings: StreamSettings, max_connections: int) -> httpx.AsyncClient:
    # Redirects are not followed: the probe should show them, not hide them.
    return httpx.AsyncClient(
        verify=tls_context(),
        headers={"User-Agent": settings.user_agent, "Accept": "multipart/x-mixed-replace, */*"},
        timeout=httpx.Timeout(None, connect=settings.connect_timeout_s),
        limits=httpx.Limits(max_connections=max_connections, max_keepalive_connections=0),
        follow_redirects=False,
    )


@asynccontextmanager
async def open_stream(
    client: httpx.AsyncClient, url: str, settings: StreamSettings
) -> AsyncIterator[OpenStream]:
    request = client.build_request("GET", url)
    try:
        response = await asyncio.wait_for(
            client.send(request, stream=True), settings.response_timeout_s
        )
    except httpx.ConnectTimeout:
        raise StreamTimeout("connect") from None
    except asyncio.TimeoutError:
        raise StreamTimeout("response") from None
    try:
        yield OpenStream(
            response.status_code, response.headers.get("content-type"), response, settings
        )
    finally:
        await response.aclose()
