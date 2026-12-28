"""Decisions taken by hand about cameras (configs/camera_review.yaml), applied on every import,
so they survive a new version of the camera workbook."""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field

from .models import Registry, Strict

Verdict = Literal["counted", "usable", "unsuitable", "offline_at_source"]


class Review(Strict):
    note: str
    # What a person or a probe concluded about the picture, and when. Shown in the dashboard.
    verdict: Verdict | None = None
    checked_at: date | None = None
    reviewed_by: str | None = None  # if not the reviewer of the whole file
    view_verified: bool | None = None
    needs_manual_verification: bool | None = None
    approach: str | None = None
    add_tags: list[str] = Field(default_factory=list)
    enabled: bool | None = None


class Reviews(Strict):
    version: Literal[1] = 1
    reviewed_by: str
    reviewed_at: date
    source: str
    cameras: dict[str, Review]

    @classmethod
    def load(cls, path: Path) -> "Reviews":
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def public_review(reviews: Reviews, camera_id: str) -> dict[str, str] | None:
    """The part of a review that the dashboard shows."""
    r = reviews.cameras.get(camera_id)
    if r is None or r.verdict is None:
        return None
    when = r.checked_at or reviews.reviewed_at
    return {"verdict": r.verdict, "checked_at": when.isoformat(), "note": r.note}


LINK_FIELDS = ("view_verified", "needs_manual_verification", "approach")


def apply_reviews(registry: Registry, reviews: Reviews) -> Registry:
    """Raises ValueError for an unknown camera, or a mapping decision on an unmapped camera."""
    known = registry.by_id()
    if unknown := set(reviews.cameras) - set(known):
        raise ValueError(f"camera_review.yaml: unknown camera ids {sorted(unknown)}")
    cameras = []
    for camera in registry.cameras:
        review = reviews.cameras.get(camera.id)
        if review is None:
            cameras.append(camera)
            continue
        link_changes = {
            f: getattr(review, f) for f in LINK_FIELDS if getattr(review, f) is not None
        }
        if link_changes and camera.intersection is None:
            raise ValueError(f"camera_review.yaml: {camera.id} has no intersection mapping")
        changes = {
            "tags": sorted({*camera.tags, *review.add_tags}),
            "review_note": f"{review.reviewed_by or reviews.reviewed_by} "
            f"{review.checked_at or reviews.reviewed_at}: "
            f"{review.note}",
        }
        if review.enabled is not None:
            changes["enabled"] = review.enabled and camera.has_stream
        if link_changes:
            changes["intersection"] = camera.intersection.model_copy(update=link_changes)
        cameras.append(camera.model_copy(update=changes))
    return registry.model_copy(update={"cameras": cameras})
