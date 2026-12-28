"""TwinSim: start/stop a twin scenario, step, read lane metrics, drive lights safely."""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

SCEN_DIR = Path(__file__).resolve().parents[2] / "scenarios" / "izmir_twin_v1"
_labels = itertools.count()


def scenario_config(name: str) -> Path:
    path = SCEN_DIR / name / f"{name}.sumocfg"
    if not path.exists():
        known = (
            sorted(p.name for p in SCEN_DIR.iterdir() if p.is_dir()) if SCEN_DIR.exists() else []
        )
        raise FileNotFoundError(f"unknown scenario {name!r}; known: {known}")
    return path


@dataclass(frozen=True)
class LaneMetrics:
    lane: str
    vehicles: int
    halted: int
    queue_veh: int
    queue_m: float
    waiting_s: float
    occupancy_pct: float


@dataclass(frozen=True)
class SignalInfo:
    tls_id: str
    state: str
    program_phase: int  # index in the light's program (own program) or -1 (controlled)
    green_phase: int | None  # PhaseMachine green index when controlled
    elapsed_s: float  # time in the current phase / mode
    controlled: bool


class _Controlled:
    """A light driven by the PhaseMachine; `request` is the only way to change it."""

    def __init__(self, tls_id: str, machine: Any) -> None:
        self.tls_id = tls_id
        self.machine = machine

    def request(self, green_phase: int | None) -> None:
        self.machine.request(green_phase)

    @property
    def n_phases(self) -> int:
        return self.machine.n_phases


def _default_backend() -> ModuleType:
    try:
        import libsumo as backend  # type: ignore[import-not-found]
    except ImportError:  # pragma: no cover - depends on the installation
        import traci as backend  # type: ignore[import-not-found,no-redef]
    return backend


class TwinSim:
    """One SUMO run of a twin scenario (context manager)."""

    def __init__(
        self,
        scenario: str,
        seed: int = 1000,
        *,
        gui: bool = False,
        extra_args: list[str] | None = None,
        backend: ModuleType | None = None,
        net_file: Path | None = None,
    ) -> None:
        self.scenario = scenario
        self.seed = seed
        self.gui = gui
        self.extra_args = list(extra_args or [])
        self._backend = backend
        self._net_file = net_file
        self._controlled: dict[str, _Controlled] = {}
        self._started = False
        self.t: Any = None

    # ------------------------------------------------------------ lifecycle
    def start(self) -> TwinSim:
        if self._started:
            return self
        self.t = self._backend or _default_backend()
        binary = "sumo-gui" if self.gui else "sumo"
        cmd = [binary, "-c", str(scenario_config(self.scenario)), "--seed", str(self.seed),
               "--step-length", "1", *self.extra_args]  # fmt: skip
        if getattr(self.t, "__name__", "") == "traci":
            self.t.start(cmd, label=f"twin{next(_labels)}")
        else:
            self.t.start(cmd)
        self._started = True
        return self

    def close(self) -> None:
        if self._started:
            self.t.close()
            self._started = False
            self._controlled.clear()

    def __enter__(self) -> TwinSim:
        return self.start()

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------ time
    @property
    def time(self) -> float:
        return float(self.t.simulation.getTime())

    def step(self, seconds: int = 1) -> None:
        """Advance whole seconds; controlled lights get their next safe state each second."""
        for _ in range(seconds):
            for c in self._controlled.values():
                self.t.trafficlight.setRedYellowGreenState(c.tls_id, c.machine.next_state())
            self.t.simulationStep()

    # ------------------------------------------------------------ signals
    def control(self, tls_id: str) -> _Controlled:
        """Hand a light to the safety layer (PhaseMachine) and return its handle."""
        if tls_id in self._controlled:
            return self._controlled[tls_id]
        from corridor_ai.common.config import SignalLimits
        from corridor_ai.sim.phase_machine import PhaseMachine
        from corridor_ai.sim.tls_model import load_tls_models

        models = load_tls_models(self._net())
        if tls_id not in models:
            raise KeyError(f"no traffic light {tls_id!r} in the twin")
        machine = PhaseMachine(tls_id, models[tls_id].green_states, SignalLimits())
        self._controlled[tls_id] = _Controlled(tls_id, machine)
        return self._controlled[tls_id]

    def signal(self, tls_id: str) -> SignalInfo:
        state = self.t.trafficlight.getRedYellowGreenState(tls_id)
        c = self._controlled.get(tls_id)
        if c is not None:
            m = c.machine
            return SignalInfo(tls_id, state, -1, m.current_green, float(m.t_in_mode), True)
        phase = int(self.t.trafficlight.getPhase(tls_id))
        spent = getattr(self.t.trafficlight, "getSpentDuration", None)
        elapsed = float(spent(tls_id)) if spent else float("nan")
        return SignalInfo(tls_id, state, phase, None, elapsed, False)

    # ------------------------------------------------------------ lanes
    def lane_metrics(self, lanes: list[str]) -> dict[str, LaneMetrics]:
        out = {}
        lane_api, veh = self.t.lane, self.t.vehicle
        for ln in lanes:
            ids = lane_api.getLastStepVehicleIDs(ln)
            halted = [v for v in ids if veh.getSpeed(v) < 0.1]
            q_m = sum(veh.getLength(v) + veh.getMinGap(v) for v in halted)
            out[ln] = LaneMetrics(
                lane=ln,
                vehicles=len(ids),
                halted=int(lane_api.getLastStepHaltingNumber(ln)),
                queue_veh=len(halted),
                queue_m=round(q_m, 1),
                waiting_s=float(lane_api.getWaitingTime(ln)),
                occupancy_pct=float(lane_api.getLastStepOccupancy(ln)) * 100,
            )
        return out

    def _net(self) -> Path:
        if self._net_file:
            return self._net_file
        return SCEN_DIR.parents[1] / "network" / "izmir_twin_v1" / "twin.net.xml.gz"
