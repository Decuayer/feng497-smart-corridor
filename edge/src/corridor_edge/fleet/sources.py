"""Which streams the fleet opens, and how large its connection budget may be."""

from __future__ import annotations

import json
from pathlib import Path

from corridor_edge.cameras.models import LocalStreams, Registry
from corridor_edge.cameras.registry import unique_streams
from corridor_edge.ingest.config import LiveSettings, Source

from .models import FleetPlan

# Decided by Demir, 2026-12-14: the ramp test never goes above 3, nor does the budget.
HARD_CEILING = 3


def fleet_sources(
    registry: Registry, streams: LocalStreams, plan: FleetPlan, settings: LiveSettings
) -> list[Source]:
    """Every camera of the plan that is not disabled for good, one Source per unique stream.
    Cameras disabled by probe evidence come along on probation (asked once a day)."""
    fleet = settings.fleet
    by_id, entries = registry.by_id(), plan.by_id()
    if unknown := set(fleet.persistent_ids) - set(entries):
        raise ValueError(f"fleet.persistent_ids not in the fleet plan: {sorted(unknown)}")
    if fleet.reference_id not in by_id:
        raise ValueError(f"fleet.reference_id {fleet.reference_id} is not a camera")
    if settings.selection.exclude:
        excluded = set(settings.selection.exclude)
    else:
        excluded = set()

    def wanted(camera_id: str) -> bool:
        e = entries.get(camera_id)
        cam = by_id.get(camera_id)
        if e is None or cam is None or camera_id in excluded:
            return False
        if e.mode != "disabled":
            return True
        return cam.enabled and cam.has_stream and e.reason.startswith("probe")

    chosen = [c for c in registry.cameras if wanted(c.id)]
    sources = []
    for url, ids in unique_streams(chosen, streams):
        persistent = bool(set(ids) & set(fleet.persistent_ids))
        sources.append(
            Source(
                url=url,
                camera_ids=ids,
                mode="stream" if persistent else "snapshot",
                hz=fleet.stream_hz if persistent else 1 / fleet.min_interval_s,
            )
        )
    if not sources:
        raise ValueError("the fleet plan selects no camera that has a stream URL")
    return sources


def latest_ramp(reports: Path) -> dict | None:
    """The newest ramp test result (reports/probe/ramp_<date>.json), or None."""
    files = sorted(reports.glob("ramp_*.json"))
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))


def check_budget(budget: int, reports: Path) -> str:
    """Raises ValueError unless the budget is 1 or proven by a ramp test. Returns why it is
    allowed, for the run log."""
    if budget > HARD_CEILING:
        raise ValueError(f"connection budget {budget} is above the hard ceiling {HARD_CEILING}")
    if budget <= 1:
        return "budget 1 (default; no ramp test needed)"
    ramp = latest_ramp(reports)
    if ramp is None:
        raise ValueError(
            f"connection budget {budget} needs a ramp test first (`probe ramp`); none found in "
            f"{reports}"
        )
    allowed = int(ramp.get("recommended_budget") or 1)
    if budget > allowed:
        raise ValueError(
            f"connection budget {budget} is above what the ramp test of {ramp.get('date')} "
            f"recommends ({allowed})"
        )
    return f"budget {budget}, proven by the ramp test of {ramp.get('date')}"
