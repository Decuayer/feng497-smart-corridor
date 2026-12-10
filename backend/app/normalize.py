"""Convert contract messages into the backend's dashboard view."""

from .models import EmergencyEvent, EmergencyRequest, QueueTelemetry, Reading

# ASSUMPTION: the contract only says `approach` is "an approach name or bearing, e.g. 'north'".
# We accept north/south/east/west (and n/s/e/w) and group lanes under N/S/E/W.
_ARMS = {
    "north": "N",
    "south": "S",
    "east": "E",
    "west": "W",
    "n": "N",
    "s": "S",
    "e": "E",
    "w": "W",
}


def arm_of(approach: str | None, lane_id: str) -> str:
    key = (approach or "").strip().lower()
    return _ARMS.get(key, key.upper() or lane_id)


def readings_from_queue(msg: QueueTelemetry) -> list[Reading]:
    """One Reading per approach. ASSUMPTION: queue length of an approach = its longest lane
    queue, occupancy = mean of the lanes that report it, counts = sum over lanes."""
    groups: dict[str, list] = {}
    for lane in msg.lanes:
        groups.setdefault(arm_of(lane.approach, lane.lane_id), []).append(lane)
    out = []
    for arm, lanes in groups.items():
        occ = [lane.occupancy for lane in lanes if lane.occupancy is not None]
        counts: dict[str, int] = {}
        for lane in lanes:
            for k, v in lane.counts.model_dump().items():
                counts[k] = counts.get(k, 0) + v
        out.append(
            Reading(
                ts=msg.timestamp,
                intersection_id=msg.intersection_id,
                approach=arm,
                queue_length_m=max(lane.queue_length_m for lane in lanes),
                occupancy_pct=round(100 * sum(occ) / len(occ), 1) if occ else 0.0,
                vehicle_counts=counts,
                inference_ms=msg.inference_latency_ms,
            )
        )
    return out


def event_from_request(req: EmergencyRequest) -> EmergencyEvent:
    route = req.route.intersection_ids if req.route else []
    if not route and req.approaching_intersection_id:
        route = [req.approaching_intersection_id]
    return EmergencyEvent(
        ts=req.timestamp,
        request_id=req.request_id,
        vehicle_id=req.vehicle_id,
        kind="fire" if req.vehicle_type == "fire_truck" else "ambulance",
        lat=req.position.lat if req.position else None,
        lon=req.position.lon if req.position else None,
        next_intersections=list(route),
        active=req.request_type != "cancel",
    )
