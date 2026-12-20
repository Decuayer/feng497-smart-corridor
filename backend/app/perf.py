"""Measured performance of the running system (GET /system/performance, ADR 0011).

Every number is timed or counted in this process, or read from the broker's own `$SYS` counters.
What was not measured yet is null, never an estimate. Standard library only.

* command path: the bridge stamps a signal command, the backend checks and forwards it, the
  controller names the command id in its next state report. The first leg compares two clocks, so it
  is only meaningful when both run on one machine (as in the demo); the second uses one clock.
* acknowledgement includes the controller's reporting interval.
"""

from __future__ import annotations

import sys
import time
from collections import Counter, OrderedDict, deque

WINDOW_S = 60.0
MAX_SAMPLES = 2000
MAX_WAITING = 500  # commands without an acknowledgement that are remembered

# $SYS topic (after "$SYS/broker/") -> name in the answer
SYS_TOPICS = {
    "clients/connected": "clients",
    "load/messages/received/1min": "received_per_min",
    "load/messages/sent/1min": "sent_per_min",
    "load/bytes/received/1min": "bytes_received_per_min",
    "load/bytes/sent/1min": "bytes_sent_per_min",
    "publish/messages/dropped": "dropped_total",
    "heap/current": "heap_bytes",
}


class Samples:
    """Values of the last WINDOW_S seconds."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self._q: deque[tuple[float, float]] = deque(maxlen=MAX_SAMPLES)

    def add(self, value: float) -> None:
        self._q.append((self.clock(), value))

    def summary(self) -> dict | None:
        limit = self.clock() - WINDOW_S
        xs = sorted(v for t, v in self._q if t >= limit)
        if not xs:
            return None
        return {
            "n": len(xs),
            "median_ms": round(xs[len(xs) // 2], 2),
            "p95_ms": round(xs[min(int(len(xs) * 0.95), len(xs) - 1)], 2),
        }


def memory_mb() -> float | None:
    """Resident memory now (Linux), else the peak (macOS), else null."""
    try:
        with open("/proc/self/status", encoding="ascii") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    try:
        import resource
    except ImportError:  # Windows
        return None
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(peak / (1024 * 1024 if sys.platform == "darwin" else 1024), 1)


class Performance:
    def __init__(self, clock=time.monotonic, cpu=time.process_time) -> None:
        self.clock, self.cpu = clock, cpu
        self.handling = Samples(clock)  # one MQTT message: parse, check, store, broadcast
        self.fanout = Samples(clock)  # one WebSocket event to every client
        self.to_backend = Samples(clock)  # bridge timestamp -> backend receives the command
        self.acknowledged = Samples(clock)  # backend forwards -> controller names the command
        self.broker: dict[str, float] = {}
        self.topics: Counter[str] = Counter()
        self.errors = 0
        self._waiting: OrderedDict[str, float] = OrderedDict()
        self._topics_then: Counter[str] = Counter()
        self._then, self._cpu_then = clock(), cpu()
        self._rates: dict[str, float] = {}
        self._cpu_pct: float | None = None

    # ---- measurements --------------------------------------------------------------------
    def message(self, kind: str, seconds: float) -> None:
        self.topics[kind] += 1
        self.handling.add(1000 * seconds)

    def forwarded(self, command_id: str) -> None:
        self._waiting[command_id] = self.clock()
        while len(self._waiting) > MAX_WAITING:
            self._waiting.popitem(last=False)

    def controller_answer(self, command_id: str) -> None:
        if (sent := self._waiting.pop(command_id, None)) is not None:
            self.acknowledged.add(1000 * (self.clock() - sent))

    def broker_value(self, topic: str, payload: bytes) -> None:
        name = SYS_TOPICS.get(topic.removeprefix("$SYS/broker/"))
        if name is None:
            return
        try:
            self.broker[name] = float(payload)
        except ValueError:
            self.errors += 1

    def tick(self) -> None:
        """Rates and CPU share since the last tick (called about once per second, used from 5 s)."""
        now = self.clock()
        if (dt := now - self._then) < 5.0:
            return
        new = self.topics - self._topics_then
        self._rates = {k: round(n / dt, 2) for k, n in sorted(new.items())}
        cpu = self.cpu()
        self._cpu_pct = round(100 * (cpu - self._cpu_then) / dt, 1)
        self._topics_then, self._then, self._cpu_then = self.topics.copy(), now, cpu

    # ---- answer --------------------------------------------------------------------------
    def view(self, uptime_s: float, rejected: int, ws_clients: int) -> dict:
        return {
            "window_s": WINDOW_S,
            "backend": {
                "uptime_s": round(uptime_s),
                "message_handling": self.handling.summary(),
                "ws_fanout": self.fanout.summary(),
                "ws_clients": ws_clients,
                "cpu_pct": self._cpu_pct,
                "memory_mb": memory_mb(),
                "messages_rejected": rejected,
                "errors": self.errors,
            },
            "commands": {
                "bridge_to_backend": self.to_backend.summary(),
                "backend_to_controller_ack": self.acknowledged.summary(),
            },
            "mqtt": {
                "broker": self.broker or None,  # null until the broker's first $SYS report
                "topics_per_s": self._rates,
            },
        }
