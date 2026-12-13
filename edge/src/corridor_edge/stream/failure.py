"""Why did a stream end? Separates a broken camera from a server in trouble.

Shared by the probe and the live supervisor, so both stop for the same reasons.
"""

from collections import Counter, deque
from dataclasses import dataclass

import httpx

from corridor_edge.cameras.state import Outcome

from .reader import StreamTimeout

BLOCKED_STATUS = (403, 429)
CHANNEL_DISABLED = "channel_disabled"  # the server's own message for one camera
NO_REPLY = "no_reply"  # empty reply after a long wait: the server cannot reach the camera
CLOSED = "closed_by_server"
ROTATION = "session_rotation"  # see Reconnect.rotation_min_age_s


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


class DropWatch:
    """When failures that a server outage would explain are enough to stop everything.

    One camera failing says little: that camera may be broken. Stop when `cameras` different
    cameras failed within `window_s`, or one camera failed `same_camera` times in that window.
    """

    def __init__(self, window_s: float = 300.0, cameras: int = 2, same_camera: int = 2) -> None:
        self.window_s, self.cameras, self.same_camera = window_s, cameras, same_camera
        self._seen: deque[tuple[float, str]] = deque()

    def add(self, now: float, camera_id: str) -> str | None:
        """Records a failure. Returns why everything should stop, or None."""
        self._seen.append((now, camera_id))
        self._seen = deque(sorted(self._seen))  # a late report may carry an earlier time
        while self._seen[0][0] < now - self.window_s:
            self._seen.popleft()
        names = Counter(c for _, c in self._seen)
        minutes = f"{self.window_s / 60:g} min"
        if len(names) >= self.cameras:
            return f"failures on {len(names)} cameras within {minutes} ({', '.join(sorted(names))})"
        if names[camera_id] >= self.same_camera:
            return f"{names[camera_id]} failures of {camera_id} within {minutes}"
        return None

    def recent(self) -> list[str]:
        return sorted({c for _, c in self._seen})
