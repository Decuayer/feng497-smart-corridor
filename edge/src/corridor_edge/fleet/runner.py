"""The camera fleet: every usable camera behind ONE global connection budget.

* The ServerGate's semaphore is the budget (`gate.max_connections`). Every connection of the
  fleet, persistent stream, snapshot visit or reference check, goes through it, so there are
  never more open connections than the budget, also during failures and reconnects.
* Persistent streams (`fleet.persistent_ids`) keep their slot. When the budget is not larger
  than their number, each gives the slot up for `stream_share.yield_s` after `hold_s`.
* The other cameras get snapshot visits from `budget - dedicated streams` workers (at least
  one), in the fair priority-weighted rotation of scheduler.Rotation, never more often than
  `fleet.min_interval_s`. A visit is a short burst (fleet.burst), then the connection closes.
* Guards (as for one stream, plus): a server-type failure of a snapshot camera counts towards
  the stop rule unless the reference camera works right after it (then it is the camera's own
  fault, limited by `camera_fault_limit`); after a counted drop every worker pauses 60-90 s;
  HTTP 403/429 stop asking that camera, 429 on three cameras stops everything; the kill switch
  closes every connection within 2 s. Nothing restarts by itself.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from corridor_edge.cameras.state import CameraStates
from corridor_edge.health.machine import Change, HealthMachine
from corridor_edge.ingest.config import LiveSettings, Source
from corridor_edge.ingest.supervisor import BurstFrame, CameraTask, Supervisor
from corridor_edge.stream.failure import ROTATION, Failure
from corridor_edge.stream.frozen import FrozenDetector
from corridor_edge.stream.reader import make_client
from corridor_edge.timing import cancel_and_wait

from .killswitch import KillSwitch
from .models import FleetPlan
from .plan import PROBATION_WEIGHT, capacity, intervals
from .scheduler import Rotation

log = logging.getLogger("corridor_edge.fleet")

REFERENCE_FRESH_S = 5.0  # a persistent reference stream with a picture this recent proves it


class ReferenceTask(CameraTask):
    """A one-picture check of the reference camera. Publishes nothing: no health messages, no
    observation, no change to the camera's own health."""

    def __init__(self, source: Source, live: Supervisor) -> None:
        super().__init__(source, live)
        self.health = HealthMachine(source.id, live.settings.health)

    async def attempt(self) -> Failure | None:
        # Each check is an independent one-picture probe; never compare against an old check.
        f = self.live.settings.freeze
        self.frozen = FrozenDetector(window_s=f.window_s, eps=f.eps)
        return await super().attempt()

    def _burst_done(self):
        self.burst = []
        return None


class FleetSupervisor(Supervisor):
    def __init__(
        self,
        sources: list[Source],
        settings: LiveSettings,
        plan: FleetPlan,
        states: CameraStates | None = None,
        on_state: Callable[[CameraStates], None] = lambda states: None,
        on_health: Callable[[Change], None] = lambda change: None,
        on_burst: Callable[[Source, list[BurstFrame]], None] = lambda source, burst: None,
        drop_log: Path | None = None,
        kill: KillSwitch | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(sources, settings, states, on_state, on_health, drop_log)
        self.plan, self.on_burst, self.clock = plan, on_burst, clock
        self.kill = kill
        fleet = settings.fleet
        self.budget = settings.gate.max_connections
        self.tasks = {c.source.id: c for c in self.cameras}
        self.streams = [c for c in self.cameras if c.source.mode == "stream"]
        self.snapshots = [c for c in self.cameras if c.source.mode == "snapshot"]
        self.shared = bool(self.snapshots) and self.budget <= len(self.streams)
        for task in self.streams:
            if self.shared:
                task.hold_s, task.yield_s = fleet.stream_share.hold_s, fleet.stream_share.yield_s
        for task in self.snapshots:
            b = fleet.burst
            task.burst_frames, task.burst_max_s, task.burst_spacing_s = (
                b.frames,
                b.max_s,
                b.spacing_s,
            )
        entries = plan.by_id()
        weights, probation = {}, set()
        for task in self.snapshots:
            entry = entries.get(task.source.id)
            group = [entries[c].tier for c in task.source.camera_ids if c in entries]
            tier = min(group) if group else 3  # a shared stream: its most important camera
            weights[task.source.id] = fleet.tiers.weights[tier]
            if entry is None or entry.probation or entry.mode == "disabled":
                probation.add(task.source.id)
        self.rotation = Rotation(
            weights, fleet.min_interval_s, fleet.reprobe_every_s, probation, PROBATION_WEIGHT
        )
        # Refresh interval each camera should expect at THIS budget (published as sampling).
        rate, stream_interval = capacity(fleet, self.budget, len(self.streams))
        planned = intervals(
            {k: (PROBATION_WEIGHT if k in probation else w) for k, w in weights.items()},
            rate,
            fleet.min_interval_s,
        )
        self.expected = {t.source.id: stream_interval for t in self.streams} | {
            k: (fleet.reprobe_every_s if k in probation else v) for k, v in planned.items()
        }
        ref = next((s for s in sources if fleet.reference_id in s.camera_ids), None)
        self.reference_source = ref
        self.reference = (
            ReferenceTask(ref.model_copy(update={"mode": "snapshot"}), self) if ref else None
        )
        self.pause_until = 0.0
        self.camera_faults: deque[tuple[float, str]] = deque()
        self.reference_checks = 0
        self.workers = max(1, self.budget - (0 if self.shared else len(self.streams)))

    # ---- sampling information for the messages -------------------------------------------
    def sampling(self, camera_id: str, burst_frames: int | None = None) -> dict:
        task = self.tasks.get(camera_id)
        mode = task.source.mode if task else "snapshot"
        out = {"mode": mode, "expected_interval_s": round(self.expected.get(camera_id, 60.0), 1)}
        if burst_frames and mode == "snapshot":
            out["burst_frames"] = burst_frames
        return out

    def burst_done(self, source: Source, burst: list[BurstFrame]) -> None:
        self.on_burst(source, burst)

    def log_drop(
        self,
        camera: CameraTask,
        failure: Failure,
        wait_s: float,
        counted: bool = True,
        note: str | None = None,
    ) -> None:
        """Pause snapshot workers after any counted drop, including persistent stream drops."""
        super().log_drop(camera, failure, wait_s, counted=counted, note=note)
        if counted and wait_s > 0:
            self.pause_until = max(self.pause_until, self.clock() + wait_s)

    # ---- the run --------------------------------------------------------------------------
    async def run(self, stop: asyncio.Event) -> None:
        """Until `stop`, the gate trips or the kill switch is pulled. Closes every connection
        before it returns."""
        self._hold_disabled()
        async with make_client(self.settings.stream, self.budget) as client:
            self.client = client
            tasks = [asyncio.create_task(c.run(), name=c.source.id) for c in self.streams]
            tasks += [
                asyncio.create_task(self._worker(), name=f"snapshots-{k}")
                for k in range(self.workers if self.snapshots else 0)
            ]
            events = [stop, self.gate.tripped]
            helpers = [asyncio.create_task(self._log_stats())]
            remove_signal = lambda: None  # noqa: E731
            if self.kill:
                events.append(self.kill.pulled)
                helpers.append(asyncio.create_task(self.kill.watch()))
                remove_signal = self.kill.install_signal()
            waiters = [asyncio.create_task(e.wait()) for e in events]
            try:
                await asyncio.wait(waiters, return_when=asyncio.FIRST_COMPLETED)
            finally:
                self.stopping = True
                if self.kill and self.kill.pulled.is_set():
                    self.gate.trip(f"kill_switch ({self.kill.reason})")
                await cancel_and_wait([*tasks, *waiters, *helpers])
                remove_signal()
                for camera in self.cameras:
                    camera.health.stop("server_guard" if self.gate.tripped.is_set() else "shutdown")

    def _hold_disabled(self) -> None:
        """Cameras this machine found disabled or silent wait for their daily re-probe."""
        now_utc = datetime.now(timezone.utc)
        for task in self.snapshots:
            for cid in task.source.camera_ids:
                if self.states.skip(cid, now_utc):
                    state = self.states.cameras[cid]
                    left = (state.last_checked - now_utc).total_seconds()
                    left += self.settings.fleet.reprobe_every_s
                    self.rotation.hold(task.source.id, self.clock() + max(0.0, left))
                    task.health.stop(f"disabled_{state.reason.value}")

    async def _worker(self) -> None:
        while not self.stopping:
            now = self.clock()
            if self.pause_until > now:
                await asyncio.sleep(min(self.pause_until - now, 1.0))
                continue
            due = self.rotation.next_due_in(now)
            if due is None:
                return
            if due > 0:
                await asyncio.sleep(min(due, 1.0))
                continue
            camera_id = self.rotation.pick(now)
            if camera_id is None:
                await asyncio.sleep(0.2)
                continue
            await self._visit(self.tasks[camera_id])

    async def _visit(self, task: CameraTask) -> None:
        camera_id = task.source.id
        failure = await task.attempt()
        if failure is None:
            self.rotation.done(camera_id, self.clock(), ok=True)
            return
        count = True
        if failure.server_drop and failure.reason != ROTATION:
            # The camera or the server? Ask the reference camera before counting it.
            count = not await self.reference_ok(camera_id, failure.reason)
            if not count:
                self._camera_fault(camera_id)
        wait = task.handle_failure(failure, count=count)
        now = self.clock()
        if wait is None:  # 403/429: not again in this run
            self.rotation.hold(camera_id, math.inf)
            return
        self.rotation.done(camera_id, now, ok=False, wait_s=wait)
        if count and failure.server_drop:
            self.pause_until = max(self.pause_until, now + wait)  # everybody waits
        if any(self.states.skip(cid, datetime.now(timezone.utc)) for cid in task.source.camera_ids):
            self.rotation.hold(camera_id, now + self.settings.fleet.reprobe_every_s)

    async def reference_ok(self, failed_id: str, reason: str) -> bool:
        """Does the reference camera work right now? A persistent reference stream with a fresh
        picture answers without a new connection; otherwise one one-picture visit."""
        if self.reference is None or failed_id == self.reference.source.id:
            return False
        stream = self.tasks.get(self.reference.source.id)
        if stream and stream.source.mode == "stream":
            age = stream.health.frame_age_s
            if stream.health.state.value in ("ONLINE", "DEGRADED") and (
                age is not None and age <= REFERENCE_FRESH_S
            ):
                return True
        self.reference_checks += 1
        failure = await self.reference.attempt()
        if failure is None:
            return True
        if failure.server_drop or failure.reason.startswith("status_"):
            log.warning("reference %s failed too (%s)", self.reference.source.id, failure.reason)
            self.gate.report_drop(self.reference.source.id, f"reference check: {failure.reason}")
            self.log_drop(self.reference, failure, 0.0, note=f"reference check after {failed_id}")
            if failure.reason == "status_429":
                self.gate.report_rate_limit(self.reference.source.id)
        else:
            log.warning("reference %s check failed (%s)", self.reference.source.id, failure.reason)
            self.log_drop(
                self.reference,
                failure,
                0.0,
                counted=False,
                note=f"reference check after {failed_id}",
            )
        return False

    def _camera_fault(self, camera_id: str) -> None:
        """A failure that the reference check put on the camera. Too many of them stop it all."""
        s = self.settings
        now = self.clock()
        self.camera_faults.append((now, camera_id))
        while self.camera_faults and self.camera_faults[0][0] < now - s.gate.stop_window_s:
            self.camera_faults.popleft()
        if len(self.camera_faults) >= s.fleet.camera_fault_limit:
            names = sorted({c for _, c in self.camera_faults})
            self.gate.trip(
                f"{len(self.camera_faults)} camera failures within "
                f"{s.gate.stop_window_s / 60:g} min although the reference worked "
                f"({', '.join(names)})"
            )

    # ---- reports --------------------------------------------------------------------------
    def fleet_report(self) -> dict:
        now = self.clock()
        slots = self.rotation.slots
        cameras = {}
        for cid, task in self.tasks.items():
            slot = slots.get(cid)
            cameras[cid] = {
                "mode": task.source.mode,
                "expected_interval_s": round(self.expected.get(cid, 0.0), 1),
                "achieved_interval_s": slot.achieved_interval_s if slot else None,
                "visits": slot.visits if slot else task.connections,
                "probation": bool(slot and slot.probation),
                "next_visit_in_s": (
                    None
                    if not slot or math.isinf(self.rotation.eligible_at(slot))
                    else round(max(0.0, self.rotation.eligible_at(slot) - now), 1)
                ),
            }
        due = sum(1 for s in slots.values() if self.rotation.eligible_at(s) <= now)
        return {
            "budget": self.budget,
            "connections_open": self.gate.open_now,
            "connections_max": self.gate.open_max,
            "connections_total": self.gate.opened_total,
            "shared_stream": self.shared,
            "workers": self.workers,
            "queue_due": due,
            "paused_for_s": round(max(0.0, self.pause_until - now), 1),
            "reference_checks": self.reference_checks,
            "camera_faults_in_window": len(self.camera_faults),
            "guard": self.gate.trip_reason or "armed",
            "guard_recent_failures": self.gate.recent_failures(),
            "kill_switch": (
                "pulled"
                if self.kill and self.kill.pulled.is_set()
                else "armed" if self.kill else "off"
            ),
            "rotation": self.rotation.report(),
            "cameras": cameras,
        }
