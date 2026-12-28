"""Vehicle-level recordings and videos of the twin (SIMULATION output, gitignored).

`record` runs one strategy with the code of the evaluation and keeps, once per second and per
view (a box around a junction), every vehicle (position, heading, size, type, speed, braking) and
every signal. `Scene` draws them: real vehicle shapes on the real lanes, with stop lines, signal
colours and brake lights. Between two recorded seconds positions are interpolated.

Queue length: from the stop line of an approach back to the last standing vehicle, following the
approach's lanes upstream; a gap of more than GAP_M ends the queue. After the start of green the
front already moves, so the first standing vehicle may be up to FRONT_M away.
"""

# ruff: noqa: E501  (captions)

from __future__ import annotations

import json
import math
import pickle
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

STANDING_MS = 2.0
GAP_M = 30.0
FRONT_M = 120.0
KINDS = {"car": 0, "light_commercial": 1, "motorcycle": 2, "bus": 3, "ambulance": 4,
         "fire_truck": 5, "kerb_stopper": 6, "incident_blocker": 7}  # fmt: skip

# RGB
GROUND, BLOCK = (232, 235, 230), (209, 211, 206)
ROAD, JUNCTION, MARK, EDGE_LINE = (86, 91, 99), (80, 85, 92), (214, 217, 221), (168, 173, 180)
SIGNAL = {"g": (38, 201, 96), "y": (250, 196, 40), "r": (232, 51, 51)}
CARS = [(236, 238, 241), (176, 182, 190), (58, 63, 71), (120, 28, 34), (33, 71, 122),
        (92, 98, 106), (201, 204, 208), (143, 116, 84)]  # fmt: skip
BODY = {1: (241, 241, 236), 2: (214, 142, 32), 3: (28, 122, 74), 4: (250, 250, 250),
        5: (200, 28, 28), 6: (246, 196, 20), 7: (246, 120, 20)}  # fmt: skip
WIDTH = {0: 1.8, 1: 2.0, 2: 0.9, 3: 2.5, 4: 2.1, 5: 2.5, 6: 1.8, 7: 1.8}


# ------------------------------------------------------------------ record
def queue_length(lengths: list[float], standing: list[list[float]]) -> float:
    """Metres from the stop line to the last standing vehicle. `lengths`: the approach's edges
    from the stop line upstream; `standing`: per edge the distances of standing vehicles' tails
    from the END of that edge."""
    marks = sorted(
        d + sum(lengths[:k]) for k, dist in enumerate(standing) for d in dist if d <= lengths[k]
    )
    end = 0.0
    for d in marks:
        if d - end > (GAP_M if end else FRONT_M):
            break
        end = d
    return end


def upstream(net, edge: str, max_m: float) -> list[str]:
    """The street in front of a stop line: the edge and, further back, the widest road into it."""
    out, total = [edge], net.getEdge(edge).getLength()
    while total < max_m:
        cand = [e for e in net.getEdge(out[-1]).getIncoming() if e.getID() not in out]
        if not cand:
            break
        name = net.getEdge(out[-1]).getName()
        best = max(cand, key=lambda e: (e.getName() == name and bool(name), e.getLaneNumber(),
                                        e.getLength()))  # fmt: skip
        out.append(best.getID())
        total += best.getLength()
    return out


def record(
    scenario: str, strategy: str, seed: int, begin_s: int, window_s: int, views: dict[str, dict],
    params: dict | None = None, ev: dict | None = None,
) -> dict[str, Any]:  # fmt: skip
    """`views`: name -> {"box": [x0, y0, x1, y1], "queues": {label: edge at the stop line}}, and
    `begin_s`: seconds after the strategy took over. `ev`: a green-wave variant (portfolio)."""
    from corridor_ai.common.registry import active_twin
    from corridor_ai.congestion import evaluate as E
    from corridor_ai.congestion import greenwave as GW
    from corridor_ai.emergency.preemption import PreemptionManager
    from corridor_ai.reporting.replay_v2 import warmed_up

    routes = None
    if ev is not None:
        from corridor_ai.common.registry import load_fixture

        cfg = GW.configure(E.experiment(scenario, seed), ev)
        routes = [GW.ev_routes(load_fixture(cfg.fixture), cfg, seed)]
    sim, ctrls, net, _, fx, _ = warmed_up(scenario, strategy, seed, params, routes)
    if ev is not None:
        manager = PreemptionManager(fx, cfg, enabled=bool(ev.get("preempt")))
        sim.second_hooks.append(manager.update)
        if ev.get("preempt"):
            ctrls = [GW.GreenWave(ctrls, manager)]
    api = sim.api
    if begin_s:
        sim.run_controllers(ctrls, begin_s)
    chains = {
        (v, label): upstream(net, edge, spec.get("max_queue_m", 3000.0))
        for v, spec in views.items()
        for label, edge in spec.get("queues", {}).items()
    }
    size: dict[str, tuple[int, float, int]] = {}  # vehicle -> (kind, length, number)
    out = {v: {"frames": [], "signals": [], "queues": {k: [] for k in spec.get("queues", {})}}
           for v, spec in views.items()}  # fmt: skip
    clock, vehicles, ev_time = [], [], []
    for _ in range(window_s):
        sim.run_controllers(ctrls, 1)
        clock.append(int(sim.time_s))
        ids = api.vehicle.getIDList()
        vehicles.append(len(ids))
        rows, evs = [], []
        for vid in ids:
            if vid not in size:
                t = api.vehicle.getTypeID(vid).split("@")[0].removesuffix("_informed")
                if api.vehicle.getVehicleClass(vid) == "emergency":
                    t = "fire_truck" if "fire" in t else "ambulance"
                size[vid] = (KINDS.get(t, 0), api.vehicle.getLength(vid), len(size))
            x, y = api.vehicle.getPosition(vid)
            kind, length, k = size[vid]
            rows.append((k, x, y, api.vehicle.getAngle(vid), kind, length,
                         api.vehicle.getSpeed(vid), api.vehicle.getAcceleration(vid)))  # fmt: skip
            if kind in (4, 5):
                evs.append((k, x, y, int(sim.time_s) - api.vehicle.getDeparture(vid)))
        ev_time.append(evs)
        a = np.array(rows, dtype=np.float32).reshape(-1, 8)
        for v, spec in views.items():
            x0, y0, x1, y1 = spec["box"]
            m = 25.0
            inside = (a[:, 1] > x0 - m) & (a[:, 1] < x1 + m) & (a[:, 2] > y0 - m) & (a[:, 2] < y1 + m)  # fmt: skip
            out[v]["frames"].append(a[inside])
            out[v]["signals"].append(dict(sim.displayed))
        for (v, label), edges in chains.items():
            stand = []
            for e in edges:
                length = net.getEdge(e).getLength()
                stand.append([length - api.vehicle.getLanePosition(x) + size[x][1]
                              for x in api.edge.getLastStepVehicleIDs(e)
                              if x in size and api.vehicle.getSpeed(x) < STANDING_MS])  # fmt: skip
            out[v]["queues"][label].append(
                queue_length([net.getEdge(e).getLength() for e in edges], stand)
            )
    violations = sim.close()["safety_violations"]
    return {
        "twin": active_twin(), "net": str(fx.net), "scenario": scenario, "strategy": strategy,
        "seed": seed, "clock": clock, "vehicles": vehicles, "ev": ev_time, "views": out,
        "boxes": {v: s["box"] for v, s in views.items()}, "safety_violations": violations,
    }  # fmt: skip


def save(rec: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(rec, protocol=5))


def load(path: Path) -> dict[str, Any]:
    return pickle.loads(path.read_bytes())  # noqa: S301 (our own recording)


# ------------------------------------------------------------------ draw
def _offset(shape: list[tuple[float, float]], d: float) -> np.ndarray:
    """Polyline moved sideways by d metres (left positive)."""
    p = np.asarray([q[:2] for q in shape], float)
    t = np.gradient(p, axis=0)
    t /= np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-9)
    return p + d * np.stack([-t[:, 1], t[:, 0]], axis=1)


@lru_cache(maxsize=2)
def backdrop(path: Path, net) -> list[tuple[list, tuple[int, int, int]]]:
    """Outlines in net coordinates: parks first, then buildings."""
    out = []
    data = json.loads(path.read_text("utf-8"))["elements"]
    for key, colour in (("leisure", (205, 226, 196)), ("building", BLOCK)):
        for e in data:
            if key in e.get("tags", {}) and len(e.get("geometry", [])) > 3:
                pts = [net.convertLonLat2XY(g["lon"], g["lat"]) for g in e["geometry"]]
                out.append((pts, colour))
    return out


class Scene:
    """Draws one view into a canvas of `size` pixels."""

    SHIFT = 4  # sub-pixel bits of OpenCV

    def __init__(self, net, box: list[float], size: tuple[int, int],
                 osm: Path | None = None) -> None:  # fmt: skip
        """`osm`: building and park outlines (Overpass JSON), only as a backdrop."""
        self.osm = osm
        self.net, self.box, self.size = net, box, size
        x0, y0, x1, y1 = box
        self.k = min(size[0] / (x1 - x0), size[1] / (y1 - y0))
        self.ox = (size[0] - (x1 - x0) * self.k) / 2 - x0 * self.k
        self.oy = (size[1] + (y1 - y0) * self.k) / 2 + y0 * self.k
        self.lights = self._stop_lines()
        self.background = self._background()

    def px(self, p) -> np.ndarray:
        p = np.asarray(p, float).reshape(-1, 2)
        return np.stack([p[:, 0] * self.k + self.ox, self.oy - p[:, 1] * self.k], axis=1)

    def _fix(self, p) -> np.ndarray:
        return np.round(self.px(p) * (1 << self.SHIFT)).astype(np.int32)

    def _visible(self, shape) -> bool:
        x0, y0, x1, y1 = self.box
        a = np.asarray([q[:2] for q in shape], float)
        return bool(a[:, 0].max() > x0 - 60 and a[:, 0].min() < x1 + 60
                    and a[:, 1].max() > y0 - 60 and a[:, 1].min() < y1 + 60)  # fmt: skip

    def _edges(self):
        return [e for e in self.net.getEdges(withInternal=False) if self._visible(e.getShape())]

    def _background(self) -> np.ndarray:
        import cv2

        img = np.full((self.size[1], self.size[0], 3), GROUND, np.uint8)
        fill = lambda pts, c: cv2.fillPoly(  # noqa: E731
            img, [self._fix(pts)], c, cv2.LINE_AA, self.SHIFT)  # fmt: skip
        if self.osm is not None and self.osm.exists():
            for shape, colour in backdrop(self.osm, self.net):
                if self._visible(shape):
                    fill(shape, colour)
        edges = self._edges()
        ribbon = lambda s, w: np.concatenate([_offset(s, w), _offset(s, -w)[::-1]])  # noqa: E731
        for grow, colour in ((1.1, EDGE_LINE), (0.0, ROAD)):
            for e in edges:
                for ln in e.getLanes():
                    s = ln.getShape()
                    if len(s) > 1:
                        fill(ribbon(s, ln.getWidth() / 2 + grow), colour)
            for n in self.net.getNodes():
                s = n.getShape()
                if len(s) > 2 and self._visible(s):
                    c = np.mean([q[:2] for q in s], axis=0)
                    pts = np.asarray([q[:2] for q in s], float)
                    d = pts - c
                    r = np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-6)
                    fill(pts + d / r * grow, colour if grow else JUNCTION)
        for e in edges:  # dashed lines between the lanes
            for ln in e.getLanes()[1:]:
                line = _offset(ln.getShape(), -ln.getWidth() / 2)
                self._dashes(img, line, MARK)
        for lines in self.lights.values():
            for _, a, b in lines:
                self._line(img, a, b, (245, 245, 245), 0.5)
        return img

    def _dashes(self, img, line: np.ndarray, colour, on: float = 3.0, off: float = 5.0) -> None:
        seg = np.linalg.norm(np.diff(line, axis=0), axis=1)
        s = np.concatenate([[0.0], np.cumsum(seg)])
        at = lambda d: [np.interp(d, s, line[:, 0]), np.interp(d, s, line[:, 1])]  # noqa: E731
        d = 2.0
        while d + on < s[-1] - 2:
            self._line(img, at(d), at(d + on), colour, 0.15)
            d += on + off

    def _line(self, img, a, b, colour, width_m: float) -> None:
        import cv2

        p = self._fix([a, b])
        cv2.line(img, tuple(map(int, p[0])), tuple(map(int, p[1])), colour,
                 max(1, round(width_m * self.k)), cv2.LINE_AA, self.SHIFT)  # fmt: skip

    def _stop_lines(self) -> dict[str, list]:
        """light -> [(link numbers of a lane, left end, right end of its stop line)]"""
        out: dict[str, list] = {}
        for t in self.net.getTrafficLights():
            lanes: dict[str, tuple[Any, list[int]]] = {}
            for a, _, i in t.getConnections():
                lanes.setdefault(a.getID(), (a, []))[1].append(i)
            rows = []
            for ln, links in lanes.values():
                s = ln.getShape()
                if not self._visible(s):
                    continue
                w = ln.getWidth() / 2 - 0.2
                rows.append((links, _offset(s, w)[-1], _offset(s, -w)[-1]))
            if rows:
                out[t.getID()] = rows
        return out

    def dots(self, now: np.ndarray, nxt: np.ndarray | None, f: float) -> np.ndarray:
        """Overview: a dot per vehicle, red standing, yellow under 20 km/h, blue moving."""
        import cv2

        img = self.background.copy()
        later = {int(r[0]): r for r in nxt} if nxt is not None else {}
        r_px = max(3, round(2.6 * self.k))
        for r in sorted(now, key=lambda r: -r[6]):
            q = later.get(int(r[0]))
            x, y, kmh = float(r[1]), float(r[2]), float(r[6]) * 3.6
            if q is not None and math.hypot(q[1] - x, q[2] - y) < 45:
                x, y = x + f * (q[1] - x), y + f * (q[2] - y)
            c = (214, 40, 40) if kmh < 5 else (240, 170, 20) if kmh < 20 else (32, 110, 210)
            p = self._fix([(x, y)])[0]
            cv2.circle(img, (int(p[0]), int(p[1])), r_px << self.SHIFT, c, -1, cv2.LINE_AA,
                       self.SHIFT)  # fmt: skip
        return img

    def frame(self, now: np.ndarray, nxt: np.ndarray | None, f: float,
              signals: dict[str, str]) -> np.ndarray:  # fmt: skip
        """The view `f` of the way from the recorded second `now` to `nxt`."""
        import cv2

        img = self.background.copy()
        for tid, rows in self.lights.items():
            state = signals.get(tid, "")
            for links, a, b in rows:
                s = [state[i].lower() for i in links if i < len(state)]
                c = "g" if "g" in s else "y" if "y" in s else "r"
                self._line(img, a, b, SIGNAL[c], 1.3)
        later = {int(r[0]): r for r in nxt} if nxt is not None else {}
        for r in sorted(now, key=lambda r: r[4] == 3):
            q = later.get(int(r[0]))
            x, y, angle = float(r[1]), float(r[2]), float(r[3])
            if q is not None and math.hypot(q[1] - x, q[2] - y) < 45:
                x, y = x + f * (q[1] - x), y + f * (q[2] - y)
                angle += f * ((q[3] - angle + 180) % 360 - 180)
            self._vehicle(img, cv2, x, y, angle, int(r[4]), float(r[5]), float(r[6]),
                          float(r[7]), int(r[0]))  # fmt: skip
        return img

    def _vehicle(self, img, cv2, x, y, angle, kind, length, speed, accel, number) -> None:
        h = math.radians(angle)
        u, v = np.array([math.sin(h), math.cos(h)]), np.array([math.cos(h), -math.sin(h)])
        w = WIDTH[kind]
        at = lambda a, b: np.array([x, y]) - u * a + v * b  # noqa: E731  a: back from the front
        poly = lambda pts, c: cv2.fillPoly(  # noqa: E731
            img, [self._fix([at(*q) for q in pts])], c, cv2.LINE_AA, self.SHIFT)  # fmt: skip
        b, c = w / 2, min(0.5, length * 0.12)
        body = [(0, -b + c), (0, b - c), (c, b), (length - c / 2, b), (length, b - c / 2),
                (length, -b + c / 2), (length - c / 2, -b), (c, -b)]  # fmt: skip
        poly([(p - 0.35 * (1 if p == 0 else -1), q * 1.18) for p, q in body], (58, 62, 68))
        poly(body, BODY.get(kind) or CARS[number % len(CARS)])
        glass = (38, 46, 58)
        if kind in (0, 1, 6, 7):
            poly([(length * 0.24, -b * 0.78), (length * 0.24, b * 0.78),
                  (length * 0.38, b * 0.7), (length * 0.38, -b * 0.7)], glass)  # fmt: skip
            poly([(length * 0.78, -b * 0.7), (length * 0.78, b * 0.7),
                  (length * 0.88, b * 0.75), (length * 0.88, -b * 0.75)], glass)  # fmt: skip
        elif kind == 3:
            poly([(0.3, -b * 0.85), (0.3, b * 0.85), (1.1, b * 0.85), (1.1, -b * 0.85)], glass)
            poly([(2.5, -b * 0.5), (2.5, b * 0.5), (5, b * 0.5), (5, -b * 0.5)], (22, 100, 60))
        elif kind in (4, 5):
            blue = (40, 90, 255) if number % 2 else (255, 60, 60)
            poly([(length * 0.3, -b * 0.8), (length * 0.3, b * 0.8), (length * 0.4, b * 0.8),
                  (length * 0.4, -b * 0.8)], blue)  # fmt: skip
            poly([(length * 0.55, -0.25), (length * 0.55, 0.25), (length * 0.85, 0.25),
                  (length * 0.85, -0.25)], (220, 30, 30))  # fmt: skip
        if kind != 2 and (speed < 0.5 or accel < -0.6):  # brake lights
            for s in (-1, 1):
                poly([(length - 0.35, s * b * 0.95), (length + 0.1, s * b * 0.95),
                      (length + 0.1, s * b * 0.45), (length - 0.35, s * b * 0.45)],
                     (255, 45, 35))  # fmt: skip


# ------------------------------------------------------------------ film
def fonts():
    from matplotlib import font_manager
    from PIL import ImageFont

    reg = font_manager.findfont("DejaVu Sans")
    bold = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans", weight="bold"))
    return lambda size, b=False: ImageFont.truetype(bold if b else reg, size)


class Film:
    """1920x1080 MP4 through ffmpeg; frames are RGB arrays."""

    def __init__(self, path: Path, fps: int = 30, size: tuple[int, int] = (1920, 1080)) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self.n = path, 0
        self.p = subprocess.Popen(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{size[0]}x{size[1]}", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
             "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
             str(path)], stdin=subprocess.PIPE)  # fmt: skip

    def add(self, img: np.ndarray) -> None:
        self.p.stdin.write(img.tobytes())
        self.n += 1

    def close(self) -> Path:
        self.p.stdin.close()
        if self.p.wait():
            raise RuntimeError(f"ffmpeg failed for {self.path}")
        return self.path
