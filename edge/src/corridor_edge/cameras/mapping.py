"""Propose which pilot intersection a camera belongs to, from coordinates only."""

from dataclasses import dataclass
from pathlib import Path

import yaml

from .geo import haversine_m
from .models import IntersectionLink, NearbyIntersection

# A joined junction is up to ~50 m wide, so the camera pole can stand that far from its centre.
OWN_RADIUS_M = 60.0
PROXY_RADIUS_M = 400.0

# Cameras named after a pilot intersection. ASSUMPTION: list taken from the camera names by hand.
# The name is only information: "ALSANCAK GAR" is 360 m from the contract's Alsancak Station.
NAMED_AFTER = {
    "alsancak-gar": "alsancak_station",
    "lozan-meydani": "lozan",
    "montro-meydani": "montro",
    "basmane-kavsagi": "basmane",
    "cankaya": "cankaya",
    "konak-pier": "konak_pier",
}


@dataclass(frozen=True)
class Pilot:
    id: str
    name: str
    lat: float
    lon: float


@dataclass(frozen=True)
class PilotArea:
    pilots: tuple[Pilot, ...]
    lat_min: float
    lat_max: float
    lon_min: float
    lon_max: float

    @classmethod
    def load(cls, path: Path) -> "PilotArea":
        doc = yaml.safe_load(path.read_text(encoding="utf-8"))
        pilots = tuple(
            Pilot(i["id"], i["display_name"], i["location"]["lat"], i["location"]["lon"])
            for i in doc["intersections"]
        )
        return cls(pilots, **doc["pilot_area"]["bbox"])

    def contains(self, lat: float, lon: float) -> bool:
        return self.lat_min <= lat <= self.lat_max and self.lon_min <= lon <= self.lon_max

    def by_distance(self, lat: float, lon: float) -> list[tuple[float, Pilot]]:
        pairs = [(haversine_m(lat, lon, p.lat, p.lon), p) for p in self.pilots]
        return sorted(pairs, key=lambda x: (x[0], x[1].id))


def link_camera(
    camera_id: str,
    lat: float | None,
    lon: float | None,
    area: PilotArea,
    own_radius_m: float = OWN_RADIUS_M,
    proxy_radius_m: float = PROXY_RADIUS_M,
) -> IntersectionLink | None:
    if lat is None or lon is None:
        return None
    near = [(d, p) for d, p in area.by_distance(lat, lon) if d <= proxy_radius_m]
    if not near:
        return None
    distance, pilot = near[0]
    return IntersectionLink(
        id=pilot.id,
        relation="own" if distance <= own_radius_m else "proxy",
        distance_m=round(distance),
        name_match=NAMED_AFTER.get(camera_id) == pilot.id,
        also_near=[NearbyIntersection(id=p.id, distance_m=round(d)) for d, p in near[1:]],
    )
