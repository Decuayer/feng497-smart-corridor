"""Live twin mode (ADR 0008): the SIMULATED demand follows the latest camera flow bins.

Scenario ``live_camera``: every few seconds a background thread reads the backend's stored
5-minute bins of ``tekel-meydani`` over REST (``GET /api/v1/cameras/tekel-meydani/flows``, a
read-only viewer login). It never contacts the camera server and never reads MQTT camera topics.
The latest completed bin sets a target flow (veh/h) on the twin edges of the camera's lanes
(contract lane map). Each simulated second :meth:`LiveDemand.step` inserts extra vehicles on
routes of the scenario that pass those edges, so that profile + extra = target.

What it touches: ``route.add`` and ``vehicle.add`` of the SUMO process, nothing else. The
controllers keep seeing only what the simulation produces; camera numbers never reach a
controller, a signal command, the emergency logic or ``control/...`` (tests in
``ai/tests/unit/test_live_demand.py``).

ASSUMPTIONS:
- Below the profile nothing is removed: a camera flow lower than the IZUM profile leaves the
  profile (reported as ``below_profile``).
- A bin is used for 5 minutes after it ends ("rolling 5 min"); with no bin younger than
  ``stale_s`` (default 10 min) or a failed read, the camera counts as offline and the demand
  falls back to the IZUM profile, with one log event per change.
- A bin with ``flow_veh_h: null`` on a lane is not used for that edge (ADR 0008 rule 4).
"""

from __future__ import annotations

import gzip
import json
import logging
import math
import random
import re
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from corridor_ai.common.paths import CONTRACTS_DIR

log = logging.getLogger("bridge.live")
CAMERA_ID = "tekel-meydani"
INTERSECTION = "alsancak_station"


def lane_edges(lane_map: Path | None = None) -> dict[str, str]:
    path = lane_map or CONTRACTS_DIR / "registry" / "lane_map.json"
    data = json.loads(path.read_text("utf-8"))["intersections"][INTERSECTION]
    return {lane: v["sumo_lane_id"].rsplit("_", 1)[0] for lane, v in data.items()}


@dataclass(frozen=True)
class Flow:
    begin: float
    end: float
    rate_per_s: float
    edges: tuple[str, ...]
    vtype: str


def read_flows(route_file: Path, edges: set[str]) -> list[Flow]:
    """Poisson flows of a scenario's route file whose route passes one of `edges`."""
    opener = gzip.open if str(route_file).endswith(".gz") else open
    with opener(route_file, "rb") as fh:
        root = ET.parse(fh).getroot()
    named = {r.get("id"): tuple(r.get("edges", "").split()) for r in root.iter("route")}
    out = []
    for f in root.iter("flow"):
        m = re.fullmatch(r"exp\(([0-9.eE+-]+)\)", f.get("period", ""))
        r = f.find("route")
        route = tuple(r.get("edges").split()) if r is not None else named.get(f.get("route"), ())
        if m and edges & set(route):
            out.append(Flow(float(f.get("begin", 0)), float(f.get("end", 0)), float(m.group(1)),
                            route, f.get("type", "DEFAULT_VEHTYPE")))  # fmt: skip
    return out


def latest_targets(bins: list[dict[str, Any]], lanes: dict[str, str]) -> dict[str, float]:
    """veh/h per twin edge from the newest bin; an edge with an unknown lane is left out."""
    if not bins:
        return {}
    b = max(bins, key=lambda x: x["bin_start"])
    out: dict[str, float | None] = {}
    for lane in b.get("lanes", []):
        edge = lanes.get(lane.get("lane_id") or lane.get("id") or "")
        if edge is None:
            continue
        f = lane.get("flow_veh_h")
        out[edge] = None if f is None or out.get(edge, 0.0) is None else out.get(edge, 0.0) + f
    return {e: v for e, v in out.items() if v is not None}


def bin_end(b: dict[str, Any]) -> float:
    start = datetime.fromisoformat(b["bin_start"].replace("Z", "+00:00")).timestamp()
    return start + float(b.get("window_s") or b.get("bin_s") or 300)


@dataclass
class LiveDemand:
    fetch: Callable[[], list[dict[str, Any]]]
    flows: list[Flow]
    lanes: dict[str, str]
    stale_s: float = 600.0
    seed: int = 0
    targets: dict[str, float] = field(default_factory=dict)
    online: bool | None = None  # None until the first read
    below_profile: list[str] = field(default_factory=list)
    inserted: int = 0
    _routes: dict[tuple[str, ...], str] = field(default_factory=dict)
    _rng: random.Random = field(init=False)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self) -> None:
        self._rng = random.Random(self.seed)

    # ---- camera side (a background thread) ---------------------------------------------------
    def refresh(self, now: float | None = None) -> str | None:
        """Read the bins once. Returns a log message when the camera goes online or offline."""
        now = time.time() if now is None else now
        try:
            bins = [b for b in self.fetch() if (b.get("window_s") or b.get("bin_s")) == 300]
            fresh = [b for b in bins if now - bin_end(b) <= self.stale_s]
            targets = latest_targets(fresh, self.lanes)
        except Exception as exc:  # network, login, format: the camera counts as offline
            log.warning("live camera bins not readable: %s", exc)
            targets = {}
        with self._lock:
            self.targets = targets
            was, self.online = self.online, bool(targets)
        if was is not None and was == self.online:
            return None
        if self.online:
            return ("Live twin: simulated demand on the camera's lanes follows the latest "
                    f"5-min bin of {CAMERA_ID} (demand only, never control).")  # fmt: skip
        return (f"Live twin: no recent 5-min bin from {CAMERA_ID}; simulated demand falls back "
                "to the IZUM profile.")  # fmt: skip

    # ---- simulation side (the bridge's loop) -------------------------------------------------
    def profile_vph(self, edge: str, t: float) -> float:
        return 3600 * sum(
            f.rate_per_s for f in self.flows if f.begin <= t < f.end and edge in f.edges
        )

    def step(self, api, t: float) -> int:
        """Insert this second's extra vehicles. Only route.add and vehicle.add are used."""
        with self._lock:
            targets = dict(self.targets)
        below, added = [], 0
        for edge, target in targets.items():
            active = [f for f in self.flows if f.begin <= t < f.end and edge in f.edges]
            extra = target - 3600 * sum(f.rate_per_s for f in active)
            if extra <= 0 or not active:
                below.append(edge)
                continue
            for _ in range(self._poisson(extra / 3600)):
                f = self._rng.choices(active, weights=[a.rate_per_s for a in active])[0]
                rid = self._routes.get(f.edges)
                if rid is None:
                    rid = self._routes[f.edges] = f"live_route_{len(self._routes)}"
                    api.route.add(rid, list(f.edges))
                api.vehicle.add(f"live_{self.inserted}", rid, typeID=f.vtype, depart="now")
                self.inserted += 1
                added += 1
        self.below_profile = below
        return added

    def _poisson(self, lam: float) -> int:
        k, p, limit = 0, 1.0, math.exp(-lam)
        while True:
            p *= self._rng.random()
            if p <= limit:
                return k
            k += 1


def rest_fetch(base_url: str, login: str, timeout_s: float = 5.0):
    """GET the camera's stored bins with a viewer login ("user:password"). Read-only."""
    user, _, password = login.partition(":")
    token: dict[str, str] = {}

    def call(path: str, body: dict | None = None) -> Any:
        headers = {"Content-Type": "application/json"}
        if "t" in token:
            headers["Authorization"] = f"Bearer {token['t']}"
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"{base_url}/api/v1{path}", data, headers,
                                     method="POST" if body else "GET")  # fmt: skip
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return json.load(r)

    def fetch() -> list[dict[str, Any]]:
        if "t" not in token:
            token["t"] = call("/auth/login", {"username": user, "password": password})[
                "access_token"
            ]
        try:
            return call(f"/cameras/{CAMERA_ID}/flows")
        except urllib.error.HTTPError as exc:
            if exc.code == 401:  # expired: log in again next time
                token.clear()
            raise

    return fetch
