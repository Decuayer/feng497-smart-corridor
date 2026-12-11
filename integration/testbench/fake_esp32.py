"""Fake ESP32 controllers of the pilot intersections.

    python -m testbench.fake_esp32 --env-file ../.env
    python -m testbench.fake_esp32 --env-file ../.env --speed 4            # bridge with --speed 4
    python -m testbench.fake_esp32 --env-file ../.env --fault stuck:lozan@30 --fault hang:montro@30

Each controller has its own MQTT connection and last will. It follows the commands that the backend
forwards (control/{id}/signal_command) and reports what it shows (control/{id}/state).

Faults, SECONDS after the start:
  stuck:ID@SECONDS  a green relay does not open any more: the interlock must lock the light out
  hang:ID@SECONDS   the firmware stops for 10 s: the watchdog must switch to flashing yellow
"""

from __future__ import annotations

import argparse
import signal
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from testbench.contracts import Light, build, parse, pilots
from testbench.controller import Board
from testbench.link import Link, environment

HEARTBEAT_S, STATE_S, STALE_S = 10.0, 5.0, 25.0
HANG_S = 10.0
STEP_S = 0.05


@dataclass(frozen=True)
class Fault:
    kind: str
    light: str
    at_s: float

    @classmethod
    def parse(cls, text: str) -> Fault:
        kind, _, rest = text.partition(":")
        light, _, at = rest.partition("@")
        if kind not in ("stuck", "hang") or light not in pilots():
            raise argparse.ArgumentTypeError("expected stuck:ID@SECONDS or hang:ID@SECONDS")
        return cls(kind, light, float(at or 0))


class Device:
    """One controller. ``link`` is a Link, or a stand-in for it in the tests."""

    def __init__(self, light: Light, now: float, real: float, faults=()) -> None:
        self.light, self.name = light, f"fake-esp32-{light.id}"
        self.board = Board(light, now, real)
        self.faults = [f for f in faults if f.light == light.id]
        self.t0 = real
        self.link = None
        self._backend_seen: float | None = None
        self._announced = 0
        self._beat = self._sent_at = float("-inf")
        self._sent: dict | None = None
        self._correlation: str | None = None

    def status(self, status: str, reason: str) -> dict:
        body = {"device_id": self.name, "intersection_id": self.light.id}
        return build("device_status", {**body, "status": status, "reason": reason}, self.name)

    @property
    def status_topic(self) -> str:
        return f"control/{self.light.id}/status"

    def step(self, now: float, real: float) -> None:
        for topic, raw in self.link.messages():
            try:
                self._receive(topic, raw, now, real)
            except ValueError as exc:
                print(f"{self.name}: ignored a message on {topic}: {exc}", flush=True)
        fresh = self._backend_seen is not None and real - self._backend_seen < STALE_S
        if not (self.link.connected and fresh):
            self.board.firmware.link_lost()
        self._inject(real - self.t0)
        self.board.step(now, real)
        if self.link.connected:
            self._report(now, real)

    def _receive(self, topic: str, raw: bytes, now: float, real: float) -> None:
        if topic == "backend/status":
            offline = parse(raw, "device_status")["payload"]["status"] == "offline"
            self._backend_seen = None if offline else real
        elif not self.board.hung:
            msg = parse(raw, "signal_command")
            self._correlation = msg["correlation_id"]
            self.board.firmware.command(msg["payload"], now)

    def _inject(self, elapsed: float) -> None:
        self.board.hung = any(
            f.kind == "hang" and f.at_s <= elapsed < f.at_s + HANG_S for f in self.faults
        )
        for f in self.faults:
            if f.kind == "stuck" and elapsed >= f.at_s and not self.board.stuck:
                first, *others = self.light.phases.values()
                alone = [a for a in first.lanes if any(self._conflicts(a, o) for o in others)]
                self.board.stuck = {min(alone)}

    def _conflicts(self, lane: str, phase) -> bool:
        return any(self.light.conflict(lane, x) for x in phase.lanes)

    def _report(self, now: float, real: float) -> None:
        if self.link.connections != self._announced:
            self._announced, self._beat, self._sent = self.link.connections, real, None
            self.link.send(self.status_topic, self.status("online", "startup"), retain=True)
        elif real - self._beat >= HEARTBEAT_S:
            self._beat = real
            self.link.send(self.status_topic, self.status("online", "heartbeat"), retain=True)
        state = self.board.state(now)
        key = {k: v for k, v in state.items() if k != "stage_elapsed_s"}
        if key != self._sent or real - self._sent_at >= STATE_S:
            self._sent, self._sent_at = key, real
            msg = build("controller_state", state, self.name, self._correlation)
            self.link.send(f"control/{self.light.id}/state", msg, retain=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--env-file", type=Path, help="file with the MQTT_* settings")
    ap.add_argument("--speed", type=float, default=1.0, help="same value as the bridge's --speed")
    ap.add_argument("--fault", type=Fault.parse, action="append", default=[])
    args = ap.parse_args(argv)
    if args.speed <= 0:
        ap.error("--speed must be above 0")
    env = environment(args.env_file)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())

    real = time.monotonic()
    devices = [Device(x, real * args.speed, real, args.fault) for x in pilots().values()]
    for d in devices:
        d.link = Link(
            env,
            "controller",
            will=(d.status_topic, d.status("offline", "last_will")),
            subscriptions=("backend/status", f"control/{d.light.id}/signal_command"),
        ).start()
    print(f"{len(devices)} fake controllers, Ctrl+C to stop", flush=True)
    try:
        while not stop.wait(STEP_S):
            real = time.monotonic()
            for d in devices:
                d.step(real * args.speed, real)
    finally:
        for d in devices:
            if d.link.connected:
                d.link.send(d.status_topic, d.status("offline", "shutdown"), retain=True)
        time.sleep(0.3)
        for d in devices:
            d.link.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
