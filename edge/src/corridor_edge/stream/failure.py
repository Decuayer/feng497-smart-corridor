"""Why did a stream end? Separates a broken camera from a server in trouble.

Shared by the probe and the live supervisor, so both stop for the same reasons.
"""

from dataclasses import dataclass

import httpx

from corridor_edge.cameras.state import Outcome

from .reader import StreamTimeout

BLOCKED_STATUS = (403, 429)
CHANNEL_DISABLED = "channel_disabled"  # the server's own message for one camera
NO_REPLY = "no_reply"  # empty reply after a long wait: the server cannot reach the camera
CLOSED = "closed_by_server"


@dataclass(frozen=True)
class Failure:
    reason: str
    server_drop: bool = False  # the server, not the camera, seems to have failed
    blocked: bool = False  # 403 or 429: do not ask again
    outcome: Outcome | None = None  # what it says about the camera, if anything


def error_name(error: BaseException) -> str:
    """Only the class of a network error: its message may contain the stream URL."""
    if isinstance(error, StreamTimeout):
        return f"timeout_{error.stage}"
    if "CERTIFICATE_VERIFY_FAILED" in str(error):
        return "TlsCertificateError"
    return type(error).__name__


def judge(
    *,
    status: int | None,
    frames: int,
    head: bytes,
    waited_s: float,
    slow_reply_s: float,
    error: StreamTimeout | httpx.HTTPError | None = None,
) -> Failure:
    """`error` is None when the server closed the stream. `waited_s` counts from the request."""
    if status not in (None, 200):
        return Failure(
            f"status_{status}", server_drop=status >= 500, blocked=status in BLOCKED_STATUS
        )
    if b"Channel is disabled" in head:
        return Failure(CHANNEL_DISABLED, outcome=Outcome.CHANNEL_DISABLED)
    if error is not None:
        stalled = isinstance(error, StreamTimeout) and error.stage == "inter_frame"
        return Failure(error_name(error), server_drop=not stalled)
    if frames == 0 and waited_s >= slow_reply_s:
        return Failure(NO_REPLY, outcome=Outcome.NO_REPLY)
    return Failure(CLOSED, server_drop=True)
