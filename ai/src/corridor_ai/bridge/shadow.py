"""Shadow baseline (ADR 0011): a second SUMO with today's plans (B0), same demand and seed.

libsumo holds one simulation per process, so the shadow runs in a child process. Both runs advance
in lock-step: the bridge sends "step" with this second's operator actions, simulates its own
second meanwhile, and then waits for the shadow's answer. Emergency vehicles drive in both runs;
only the live run gives them a green wave. The shadow controls nothing and publishes nothing.
"""

from __future__ import annotations

import logging
import multiprocessing as mp
import time
from typing import Any

from corridor_ai.common.config import ExperimentConfig
from corridor_ai.common.registry import Fixture

log = logging.getLogger("bridge.shadow")
Action = tuple[str, dict[str, Any]]
TIMEOUT_S = 60.0
TAKEOVER = "takeover"  # the live run changed its strategy: both count from this second


def _run(conn, fixture: Fixture, cfg: ExperimentConfig, seed: int, files: list, pct: int) -> None:
    from corridor_ai.bridge.actions import SimActions
    from corridor_ai.bridge.live_metrics import SAMPLE_S, Totals
    from corridor_ai.control.fixed_time import fixed_time_controller
    from corridor_ai.sim.core import CorridorSim

    sim = CorridorSim(fixture, cfg, seed=seed, extra_route_files=files)
    sim.start()
    try:
        plans = fixed_time_controller(sim.models, cfg.limits)
        actions = SimActions(sim)
        if pct != 100:
            actions.do_demand(pct)
        sim.run_controllers([plans], cfg.sim.warmup_s)
        totals = Totals(sim)
        conn.send("ready")
        while (todo := conn.recv()) is not None:
            began = time.perf_counter()
            for name, kw in todo:
                if name == TAKEOVER:
                    totals.takeover(sim)
                else:
                    actions.apply(name, kw)
            sim.step_second(plans.act(sim))
            actions.after_step()
            if int(sim.time_s) % SAMPLE_S == 0:
                totals.sample(sim)
            ms = round(1000 * (time.perf_counter() - began), 2)
            conn.send({**totals.payload(), "sim_step_ms": ms, "time_s": sim.time_s})
    except (EOFError, BrokenPipeError):  # the bridge is gone
        pass
    finally:
        sim.close()


class Shadow:
    def __init__(self, fixture: Fixture, cfg: ExperimentConfig, seed: int, files: list, pct: int):
        ctx = mp.get_context("spawn")
        self.conn, child = ctx.Pipe()
        self.process = ctx.Process(
            target=_run, args=(child, fixture, cfg, seed, files, pct), daemon=True
        )
        self.process.start()
        child.close()
        self.latest: dict[str, Any] | None = None
        self.time_s = 0.0

    def _receive(self) -> Any:
        if not self.conn.poll(TIMEOUT_S):
            raise RuntimeError("the shadow simulation does not answer")
        return self.conn.recv()

    def wait_ready(self) -> None:
        if self._receive() != "ready":
            raise RuntimeError("unexpected answer of the shadow simulation")

    def begin_step(self, actions: list[Action]) -> None:
        self.conn.send(actions)

    def end_step(self) -> None:
        answer = self._receive()
        self.time_s = answer.pop("time_s")
        self.latest = answer

    def close(self) -> None:
        try:
            self.conn.send(None)
            self.process.join(10)
        except (OSError, ValueError):
            pass
        if self.process.is_alive():
            self.process.terminate()
            self.process.join(5)
        self.conn.close()
