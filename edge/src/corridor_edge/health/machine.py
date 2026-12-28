"""Health of one camera: STARTING -> ONLINE <-> DEGRADED -> FROZEN / OFFLINE -> BACKOFF -> ..."""

import random
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class State(str, Enum):
    STARTING = "STARTING"
    ONLINE = "ONLINE"
    DEGRADED = "DEGRADED"
    FROZEN = "FROZEN"
    OFFLINE = "OFFLINE"
    BACKOFF = "BACKOFF"


UP = (State.ONLINE, State.DEGRADED)
FPS_MIN_PICTURES = 3


class HealthSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backoff_initial_s: float = Field(1.0, gt=0)
    backoff_cap_s: float = Field(60.0, gt=0)
    backoff_jitter: float = Field(0.5, ge=0, le=1, description="share of the delay that varies")
    circuit_failures: int = Field(5, ge=1, description="failures in a row that open the circuit")
    circuit_retry_s: float = Field(300.0, gt=0)
    stable_s: float = Field(30.0, ge=0, description="up this long = earlier failures are forgotten")


@dataclass(frozen=True)
class Change:
    camera_id: str
    old: State
    new: State
    reason: str | None


@dataclass
class HealthMachine:
    camera_id: str
    settings: HealthSettings = field(default_factory=HealthSettings)
    on_change: Callable[[Change], None] = lambda change: None
    clock: Callable[[], float] = time.monotonic
    rng: random.Random = field(default_factory=random.Random)
    state: State = State.STARTING
    reason: str | None = None
    failures: int = 0  # in a row
    total_failures: int = 0

    def __post_init__(self) -> None:
        self._since = self._born = self.clock()
        self._up_s = 0.0
        self._up_since: float | None = None
        self.last_frame_at: float | None = None
        self._arrivals: deque[float] = deque(maxlen=50)

    def _set(self, new: State, reason: str | None = None) -> None:
        old, now = self.state, self.clock()
        self.reason = reason
        if new is old:
            return
        if old in UP and new not in UP:
            # Up until the last picture: waiting for one that never came does not count.
            self._up_s += max(0.0, self.last_frame_at - self._up_since)
            self._up_since = None
        elif new in UP and old not in UP:
            self._up_since = now
        self.state, self._since = new, now
        self.on_change(Change(self.camera_id, old, new, reason))

    def connecting(self) -> None:
        if self.state not in UP:  # a camera in snapshot mode stays ONLINE between snapshots
            self._arrivals.clear()
            self._set(State.STARTING)

    def frame(self, problem: str | None = None) -> None:
        """A picture arrived. `problem` (e.g. low_fps) makes it DEGRADED."""
        now = self.last_frame_at = self.clock()
        self._arrivals.append(now)
        self._set(State.DEGRADED if problem else State.ONLINE, problem)
        if self.failures and now - self._up_since >= self.settings.stable_s:
            self.failures = 0

    def fail(self, reason: str, frozen: bool = False) -> float:
        """The stream ended. Returns how many seconds to wait before the next attempt."""
        self._set(State.FROZEN if frozen else State.OFFLINE, reason)
        self.failures += 1
        self.total_failures += 1
        s = self.settings
        if self.circuit_open:
            delay = s.circuit_retry_s
        else:
            # min() on the exponent: 2**1000 does not fit into a float
            delay = min(s.backoff_cap_s, s.backoff_initial_s * 2 ** min(self.failures - 1, 30))
        delay *= 1 - s.backoff_jitter * self.rng.random()
        self._set(State.BACKOFF, reason)
        return delay

    def stop(self, reason: str) -> None:
        self._set(State.OFFLINE, reason)

    @property
    def circuit_open(self) -> bool:
        return self.failures >= self.settings.circuit_failures

    @property
    def availability(self) -> float:
        now = self.clock()
        up = self._up_s + (now - self._up_since if self._up_since is not None else 0.0)
        return up / max(now - self._born, 1e-9) if now > self._born else 0.0

    @property
    def frame_age_s(self) -> float | None:
        return None if self.last_frame_at is None else self.clock() - self.last_frame_at

    @property
    def fps_known(self) -> bool:
        """A rate from fewer pictures says nothing: the first two of a stream always look slow."""
        return len(self._arrivals) >= FPS_MIN_PICTURES

    @property
    def fps(self) -> float:
        """Pictures per second over the last (at most 50) arrivals, 0 when they stopped."""
        if len(self._arrivals) < 2:
            return 0.0
        return (len(self._arrivals) - 1) / max(self.clock() - self._arrivals[0], 1e-9)
