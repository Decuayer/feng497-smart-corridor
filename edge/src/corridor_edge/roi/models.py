"""configs/roi/<camera_id>.yaml: lanes drawn on one picture of the camera.

Coordinates are pixels of the picture they were drawn on (`image_size`); pictures of another
size are matched by scaling, which assumes the same view (ASSUMPTION: the server only rescales).
"""

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from corridor_edge.flow.counter import CountLine

Point = tuple[float, float]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# As in shared/contracts queue_telemetry: the side the traffic comes from; _2 = second arm.
COMPASS = ("north", "north_east", "east", "south_east", "south", "south_west", "west", "north_west")
APPROACH = rf"^(TBD|({'|'.join(COMPASS)})(_[2-9])?)$"


class Lane(Strict):
    # Default {approach}_{n}, n = 1 at the kerb, as in shared/contracts/registry/lane_map.json.
    id: str = Field(pattern=r"^[A-Za-z0-9_-]+$")
    approach: str = Field("TBD", pattern=APPROACH)
    direction: Literal["straight", "left", "right", "straight_left", "straight_right", "TBD"] = (
        "TBD"
    )
    description: str = ""  # free text, e.g. "Gazi Bulvari towards the station"
    polygon: list[Point] = Field(min_length=3)


class Homography(Strict):
    """Four picture points and where they are on the ground, in metres (any local frame)."""

    image: list[Point] = Field(min_length=4, max_length=4)
    ground_m: list[Point] = Field(min_length=4, max_length=4)


class Roi(Strict):
    version: Literal[1] = 1
    camera_id: str
    image_size: tuple[int, int]  # width, height of the picture the lanes were drawn on
    drawn_on: str = Field(description="which picture: e.g. 'portal screenshot 2026-12-12 10:30'")
    drawn_by: str
    drawn_at: date
    lanes: list[Lane] = Field(min_length=1)
    stop_line: list[Point] | None = Field(None, min_length=2, max_length=2)
    homography: Homography | None = None
    # Virtual count lines for flow counting (corridor_edge.flow.counter), one or more per lane.
    count_lines: list[CountLine] = Field(default_factory=list)

    @model_validator(mode="after")
    def _unique(self) -> "Roi":
        ids = [lane.id for lane in self.lanes]
        if len(ids) != len(set(ids)):
            raise ValueError(f"lane ids must be unique: {ids}")
        line_ids = [line.id for line in self.count_lines]
        if len(line_ids) != len(set(line_ids)):
            raise ValueError(f"count line ids must be unique: {line_ids}")
        if unknown := {line.lane for line in self.count_lines} - set(ids):
            raise ValueError(f"count lines name unknown lanes: {sorted(unknown)}")
        return self

    @classmethod
    def load(cls, path: Path) -> "Roi":
        try:
            return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except Exception as exc:
            raise ValueError(f"{path.name}: {exc}") from exc

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = self.model_dump(mode="json")
        header = f"# Lanes of {self.camera_id}. Written by `corridor_edge roi-tool`.\n"
        path.write_text(header + yaml.safe_dump(data, sort_keys=False, allow_unicode=True), "utf-8")


def kerb_lane_ids(lanes: list[Lane]) -> set[str]:
    """The kerb lane of each approach: id `{approach}_1`, as in lane_map.json."""
    return {lane.id for lane in lanes if lane.id == f"{lane.approach}_1"}


def lane_warnings(lanes: list[Lane], known_ids: list[str]) -> list[str]:
    """Lane ids missing from lane_map.json, and approaches without a kerb lane."""
    out = []
    if known_ids:
        for lane in lanes:
            if lane.id not in known_ids:
                out.append(
                    f"lane id {lane.id} is not in lane_map.json: the backend cannot match it to "
                    "a SUMO lane (ask Öykü)"
                )
    kerb = kerb_lane_ids(lanes)
    for approach in dict.fromkeys(lane.approach for lane in lanes if lane.approach != "TBD"):
        if not any(lane.approach == approach and lane.id in kerb for lane in lanes):
            out.append(f"approach {approach}: no lane {approach}_1, so the kerb lane is unknown")
    return out


def load_rois(directory: Path) -> dict[str, Roi]:
    rois = {}
    for path in sorted(directory.glob("*.yaml")):
        roi = Roi.load(path)
        if roi.camera_id != path.stem:
            raise ValueError(f"{path.name}: camera_id is {roi.camera_id}")
        rois[roi.camera_id] = roi
    return rois
