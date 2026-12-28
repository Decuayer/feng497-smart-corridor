"""Compliant traffic-light programs from a set of green states (pure Python, no SUMO).

Used by the osm_alsancak_v1 build (ai/scripts/build_osm_v1.py) to rebuild the
program of EVERY light, so that SUMO's own program and the PhaseMachine agree:

* the distinct green states are kept in program order;
* a green state whose green links are a subset of another state's green links,
  differing by at most ``near_dup_max`` links, is a near-duplicate and is dropped
  (the other state serves every link it serves);
* each green lasts its planned duration clamped to [min_green, max_green], then
  yellow (3 s) and all-red (1 s), built with the PhaseMachine's own
  ``transition_states`` ("full" mode: every green link turns yellow, then all red).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from corridor_ai.common.config import SignalLimits
from corridor_ai.sim.phase_machine import transition_states
from corridor_ai.sim.tls_model import GREEN_CHARS, is_green_state


def green_links(state: str) -> frozenset[int]:
    return frozenset(i for i, c in enumerate(state) if c in GREEN_CHARS)


def near_duplicates(states: list[str], max_links: int) -> list[tuple[int, int]]:
    """(dropped, kept) index pairs: state `dropped` is dominated by state `kept`."""
    sets = [green_links(s) for s in states]
    out: list[tuple[int, int]] = []
    dropped: set[int] = set()
    for i, a in enumerate(sets):
        for j, b in enumerate(sets):
            if i == j or j in dropped or i in dropped:
                continue
            if a <= b and len(b - a) <= max_links and (a != b or i > j):
                out.append((i, j))
                dropped.add(i)
                break
    return out


@dataclass(frozen=True)
class Plan:
    greens: tuple[str, ...]
    green_s: tuple[int, ...]
    dropped: tuple[tuple[str, str], ...]  # (dropped state, kept state)
    fixes: tuple[str, ...] = ()  # conflict resolutions applied to the green states
    source: str = "netconvert"  # or "synthesized" (netbuild.synth)

    def phases(self, limits: SignalLimits) -> list[tuple[str, int]]:
        """Full cycle: green -> yellow -> all-red for every green, in order."""
        out: list[tuple[str, int]] = []
        n = len(self.greens)
        for k, (g, d) in enumerate(zip(self.greens, self.green_s, strict=True)):
            out.append((g, d))
            if n > 1:
                yellow, red = transition_states(g, self.greens[(k + 1) % n], "full")
                out += [(yellow, limits.yellow_s), (red, limits.all_red_s)]
        return out


Fixer = Callable[[list[str]], tuple[list[str], list[str]]]


def build_plan(
    program: list[tuple[str, float]],
    limits: SignalLimits,
    near_dup_max: int,
    fix: Fixer | None = None,
    source: str = "netconvert",
) -> Plan:
    """Plan from an existing program [(state, duration)]: distinct greens (after the
    optional conflict `fix`), near-duplicates dropped, durations clamped."""
    greens: list[str] = []
    durs: list[float] = []
    for state, dur in program:
        if is_green_state(state) and state not in greens:
            greens.append(state)
            durs.append(dur)
    if not greens:
        raise ValueError("program has no green state")
    fixes: list[str] = []
    if fix is not None:
        fixed, fixes = fix(greens)
        merged: dict[str, float] = {}
        for st, d in zip(fixed, durs, strict=True):  # a fix may make two states equal
            merged[st] = max(merged.get(st, 0.0), d)
        greens, durs = list(merged), list(merged.values())
    pairs = near_duplicates(greens, near_dup_max)
    drop = {i for i, _ in pairs}
    dropped = tuple((greens[i], greens[j]) for i, j in pairs)
    keep = [k for k in range(len(greens)) if k not in drop]
    clamp = [int(min(max(round(durs[k]), limits.min_green_s), limits.max_green_s)) for k in keep]
    return Plan(tuple(greens[k] for k in keep), tuple(clamp), dropped, tuple(fixes), source)


def plan_issues(phases: list[tuple[str, int]], limits: SignalLimits) -> list[str]:
    """Timing rules a program must meet (empty list = compliant)."""
    issues = []
    greens = [(s, d) for s, d in phases if is_green_state(s)]
    if len(greens) > 1:
        for s, d in greens:
            if not limits.min_green_s <= d <= limits.max_green_s:
                issues.append(f"green {s} lasts {d} s")
    for k, (s, d) in enumerate(phases):
        if any(c in "yY" for c in s):
            if d != limits.yellow_s:
                issues.append(f"yellow {s} lasts {d} s")
            nxt = phases[(k + 1) % len(phases)]
            if set(nxt[0]) - set("rs") or nxt[1] != limits.all_red_s:
                issues.append(f"yellow {s} not followed by {limits.all_red_s} s all-red")
    if len({s for s, _ in greens}) != len(greens):
        issues.append("repeated green state")
    return issues


def equal_split(n_greens: int, cycle_s: int, limits: SignalLimits) -> int:
    """Green time per phase when `n_greens` phases share one cycle equally."""
    lost = n_greens * (limits.yellow_s + limits.all_red_s) if n_greens > 1 else 0
    return int(
        min(max((cycle_s - lost) // max(n_greens, 1), limits.min_green_s), limits.max_green_s)
    )
