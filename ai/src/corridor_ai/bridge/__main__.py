"""Run the AI live against SUMO and the backend.

    python -m corridor_ai.bridge --env-file .env                       # Webster control
    python -m corridor_ai.bridge --env-file .env --policy <model.pt>   # trained IPPO / DQN
    python -m corridor_ai.bridge --env-file .env --controller dqn      # AI_CHECKPOINT_DQN

Runtime commands (DRAFT ``ai/control``, ADR 0009) come from the backend's REST API: controller
(switched at a phase boundary), scenario, speed, an emergency vehicle, reset. The answer and the
current state go out in ``ai/status`` (``runtime``).

Needs a running broker and backend (backend/README.md). SUMO stands in for the streets: the
bridge also plays the cameras and the emergency transponders, each with its own broker account.
``--no-cameras`` turns the cameras off when real or fake edge devices send the telemetry.

Send the process SIGUSR1 for an extra ambulance: ``kill -USR1 <pid>``, or with Docker
``docker compose kill -s SIGUSR1 ai-bridge``. Verified requests of transponders outside the
simulation also add a vehicle.

With ``--speed`` above 1 the simulation runs faster than real time. Controllers on the bench
follow real time, so keep 1 when hardware is connected.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading
import time
from pathlib import Path

from corridor_ai.bridge import live_demand
from corridor_ai.bridge.link import Client, LinkMonitor, MqttSettings, environment
from corridor_ai.bridge.messages import build, parse
from corridor_ai.bridge.runner import CONTROLLERS, LEARNED, Bridge
from corridor_ai.bridge.runtime import Runtime
from corridor_ai.bridge.world import Transponders
from corridor_ai.common.config import load_experiment_config
from corridor_ai.common.registry import load_fixture
from corridor_ai.congestion.evaluate import portfolio

log = logging.getLogger("bridge")


def arguments(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--fixture", default="izmir_twin_v2_pm_peak_100")
    ap.add_argument("--policy", default=None, help="a checkpoint (.pt); sets --controller")
    ap.add_argument(
        "--controller",
        choices=CONTROLLERS,
        default=None,
        help="start controller (default: AI_CONTROLLER, else webster); dqn/ippo use "
        "AI_CHECKPOINT_DQN / AI_CHECKPOINT_IPPO and fall back to Webster without them",
    )
    ap.add_argument("--config", type=Path, nargs="*", default=[Path("ai/configs/emergency.yaml")])
    ap.add_argument("--control-mode", choices=("six", "corridor", "network"), default="network")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--demand", type=int, default=100, help="demand in %% of the scenario")
    ap.add_argument("--guard", action="store_true", help="spillback guard (S4)")
    ap.add_argument("--gate", action="store_true", help="perimeter gating (S5)")
    ap.add_argument("--shadow", action="store_true", help="run the baseline next to it")
    ap.add_argument("--speed", type=float, default=1.0, help="simulated seconds per second")
    ap.add_argument("--episodes", type=int, default=0, help="hours to run; 0 = until Ctrl+C")
    ap.add_argument("--no-cameras", action="store_true")
    ap.add_argument("--gui", action="store_true", help="show SUMO's window")
    ap.add_argument("--env-file", type=Path, help="file with the MQTT_* and V2I_KEYS settings")
    args = ap.parse_args(argv)
    if args.speed <= 0:
        ap.error("--speed must be above 0")
    return args


def password(env: dict[str, str], account: str) -> str:
    value = env.get(f"MQTT_{account.upper()}_PASSWORD")
    if not value:
        sys.exit(
            f"MQTT_{account.upper()}_PASSWORD is not set. Create .env with "
            "`python scripts/init_env.py` and pass --env-file .env"
        )
    return value


def main(argv: list[str] | None = None) -> int:
    args = arguments(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    env = environment(args.env_file)
    settings = MqttSettings.from_env(env)
    cfg = load_experiment_config(
        *args.config,
        overrides={
            **{f"sim.{k}": v for k, v in portfolio()["sim"].items()},
            "env.control_mode": args.control_mode,
            "emergency.preempt_lights": "network",
            "sim.gui": args.gui,
            "sim.write_tripinfo": False,
        },
    )
    keys = Transponders.parse_keys(env.get("V2I_KEYS", ""))
    if not keys:
        log.warning("V2I_KEYS is empty: emergency vehicles get no priority")
    checkpoints = {
        k: env.get(f"AI_CHECKPOINT_{k.upper()}") or os.environ.get(f"AI_CHECKPOINT_{k.upper()}")
        for k in LEARNED
    }
    checkpoints = {k: v for k, v in checkpoints.items() if v}
    start = args.policy or args.controller or env.get("AI_CONTROLLER") or "webster"
    if start in LEARNED and start not in checkpoints:
        log.warning("no %s checkpoint: starting with Webster", start.upper())
        start = "webster"
    bridge = Bridge(load_fixture(args.fixture), cfg, start, keys, checkpoints)
    bridge.guard, bridge.gate = args.guard, args.gate
    bridge.demand_pct, bridge.shadow_on = args.demand, args.shadow
    runtime = Runtime(args.fixture, speed=args.speed)
    sim_time = lambda: bridge.sim.time_s if bridge.sim is not None else None  # noqa: E731

    ai = Client(
        settings, "ai", password(env, "ai"), "ai/status",
        lambda s, r: {"device_id": "ai-bridge", "status": s, "reason": r,
                      "runtime": runtime.payload(bridge, sim_time())},
        ("emergency/request", "backend/status", "ai/control"),
    )  # fmt: skip
    v2i = Client(
        settings, "v2i", password(env, "v2i"), "v2i/status",
        lambda s, r: {"device_id": "sumo-v2i", "status": s, "reason": r},
    )  # fmt: skip
    cameras = {}
    for light in [] if args.no_cameras else bridge.pilots:
        cameras[light.id] = Client(
            settings, "edge", password(env, "edge"), f"edge/{light.id}/status",
            lambda s, r, i=light.id: {
                "device_id": f"sumo-camera-{i}", "intersection_id": i, "status": s, "reason": r,
            },
        )  # fmt: skip
    clients = [ai, v2i, *cameras.values()]

    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    ambulance = threading.Event()
    if hasattr(signal, "SIGUSR1"):  # not on Windows
        signal.signal(signal.SIGUSR1, lambda *_: ambulance.set())
    for c in clients:
        c.start()
    monitor = LinkMonitor()
    live = LiveTwin(env, stop)
    wait_for_backend(monitor, ai, stop)
    episode = 0
    try:
        while not stop.is_set() and (args.episodes == 0 or episode < args.episodes):
            if bridge.fixture.name != runtime.fixture:
                bridge.fixture = load_fixture(runtime.fixture)
            log.info(
                "starting SUMO: %s, seed %d (warm-up first)", runtime.fixture, args.seed + episode
            )
            bridge.start(args.seed + episode)
            ai.publish_status()
            live.prepare(bridge, runtime)
            run(bridge, runtime, stop, monitor, ai, v2i, cameras, ambulance, live)
            log.info("simulation ended: %s", bridge.close())
            if runtime.restart:  # scenario change or reset: same seed, new SUMO
                runtime.restart = False
                continue
            episode += 1
    finally:
        bridge.close()
        for c in clients:
            c.stop()
    return 0


def receive(
    monitor: LinkMonitor, ai: Client, bridge: Bridge | None, runtime: Runtime | None = None
) -> None:
    for topic, raw in ai.messages():
        try:
            if topic == "backend/status":
                monitor.backend_status(parse(raw, "device_status")["payload"]["status"])
            elif topic == "ai/control":
                msg = parse(raw, "ai_control")
                if msg["source"] != "backend":
                    raise ValueError("ai/control must come from the backend")
                if bridge is None or runtime is None:
                    raise ValueError("not running yet")
                runtime.apply(bridge, msg["payload"])
                ai.publish_status()
            elif bridge is not None:
                bridge.emergency(parse(raw, "emergency_request"))
        except ValueError as exc:
            log.warning("ignored a message on %s: %s", topic, exc)


def wait_for_backend(monitor: LinkMonitor, ai: Client, stop, timeout_s: float = 15.0) -> None:
    deadline = time.monotonic() + timeout_s
    while not monitor.up and time.monotonic() < deadline and not stop.is_set():
        receive(monitor, ai, None)
        monitor.update(ai.connected)
        stop.wait(0.2)
    if not monitor.up:
        log.warning("no backend yet: starting with local Webster control")


class LiveTwin:
    """The live twin mode around :class:`live_demand.LiveDemand`: a reader thread for the
    backend's stored camera bins and the per-second insertion, only in scenario live_camera.
    Camera numbers set the simulated demand and nothing else (ADR 0008)."""

    def __init__(self, env: dict[str, str], stop: threading.Event) -> None:
        login = env.get("LIVE_TWIN_API_LOGIN") or os.environ.get("LIVE_TWIN_API_LOGIN", "")
        url = env.get("BACKEND_URL") or os.environ.get("BACKEND_URL", "http://localhost:8000")
        self.fetch = live_demand.rest_fetch(url.rstrip("/"), login) if login else None
        self.stop, self.demand = stop, None
        self.messages: list[str] = []
        self._thread: threading.Thread | None = None

    def prepare(self, bridge: Bridge, runtime: Runtime) -> None:
        self.demand = None
        if runtime.scenario != "live_camera":
            return
        if self.fetch is None:
            self.messages.append("Live twin: LIVE_TWIN_API_LOGIN is not set; the simulated "
                                 "demand stays on the IZUM profile.")  # fmt: skip
            return
        lanes = live_demand.lane_edges()
        path = Path(bridge.fixture.demand["path"])
        self.demand = live_demand.LiveDemand(
            self.fetch, live_demand.read_flows(path, set(lanes.values())), lanes
        )
        if self._thread is None:
            self._thread = threading.Thread(target=self._read, daemon=True, name="live-twin")
            self._thread.start()

    def _read(self) -> None:
        while not self.stop.is_set():
            if (d := self.demand) is not None and (msg := d.refresh()):
                self.messages.append(msg)
            self.stop.wait(30.0)

    def step(self, api, t: float) -> None:
        if self.demand is not None:
            self.demand.step(api, t)

    def events(self) -> list[dict]:
        """v0.2 system_log_event payloads of the mode changes since the last call."""
        out = [
            {"component": "ai", "severity": "info" if "follows" in m else "warning",
             "event_type": "other", "message": m, "data": {"kind": "live_twin_demand"}}
            for m in self.messages
        ]  # fmt: skip
        self.messages.clear()
        return out


def run(
    bridge: Bridge,
    runtime: Runtime,
    stop,
    monitor: LinkMonitor,
    ai,
    v2i,
    cameras,
    ambulance,
    live: LiveTwin | None = None,
) -> None:
    sim, clients = bridge.sim, [ai, v2i, *cameras.values()]
    next_step = time.monotonic()
    last_tick = last_camera = 0.0
    sent = 0
    while not sim.done and not stop.is_set() and not runtime.restart:
        receive(monitor, ai, bridge, runtime)
        if (change := monitor.update(ai.connected)) is not None:
            log.warning("backend link %s", "up" if change else "lost: local Webster control")
        ai.hold = not monitor.up
        bridge.set_link(monitor.up)
        if ambulance.is_set():
            ambulance.clear()
            log.info("ambulance on demand: %s", bridge.add_emergency())

        out, t = bridge.step(), sim.time_s
        if live is not None:  # live twin: camera bins -> simulated demand only (ADR 0008)
            live.step(sim.api, t)
            for body in live.events():
                ai.send("logs/ai", build("system_log_event", body, sim_time_s=t), keep=True)
        if bridge.switched:
            runtime.switched(bridge.switched)
            ai.publish_status()
        for body in out.commands:
            corr = body.get("emergency_request_id")
            msg = build("signal_command", body, correlation_id=corr, sim_time_s=t)
            ai.send(f"ai/{body['intersection_id']}/signal_command", msg)
        for corr, body in out.events:
            msg = build("system_log_event", body, correlation_id=corr, sim_time_s=t)
            ai.send("logs/ai", msg, keep=True)
        for corr, body in out.frames:
            msg = build(
                "v2i_emergency_raw", body, source="sumo-v2i", correlation_id=corr, sim_time_s=t
            )
            v2i.send("v2i/emergency/raw", msg)
        now = time.monotonic()
        if now - last_camera >= 0.9:  # 1 Hz in real time, whatever the simulation speed
            last_camera = now
            for body in out.telemetry if cameras else ():
                iid = body["intersection_id"]
                source = f"sumo-camera-{iid}"
                msg = build("queue_telemetry", body, source=source, sim_time_s=t)
                cameras[iid].send(f"edge/{iid}/queue", msg, qos=0)
        if now - last_tick >= 1.0:
            last_tick = now
            ai.send(
                "ai/metrics", build("sim_metrics", bridge.metrics_payload(), sim_time_s=t), qos=0
            )
            for c in clients:
                c.tick()
        sent += len(out.commands)
        if int(t) % 60 == 0:
            log.info("t=%ds control=%s commands=%d", t, bridge.commands.mode, sent)

        next_step += 1.0 / runtime.speed
        delay = next_step - time.monotonic()
        if delay > 0:
            stop.wait(delay)
        elif delay < -5:
            log.warning("the simulation is %.0f s behind real time", -delay)
            next_step = time.monotonic()


if __name__ == "__main__":
    raise SystemExit(main())
