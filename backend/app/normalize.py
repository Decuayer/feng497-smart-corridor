"""Convert contract messages into the backend's dashboard view."""

from .contracts.models import EmergencyRequest, QueueTelemetry, VehicleCounts
from .messages import Message
from .models import EmergencyEvent, Reading

_SIDES = {"north": "N", "east": "E", "south": "S", "west": "W"}
_CLASSES = tuple(VehicleCounts.model_fields)


def arm_of(approach: str) -> str:
    """Short label of a contract approach: north -> N, north_east -> NE, north_2 -> N2."""
    return "".join(_SIDES.get(part, part) for part in approach.split("_"))


def readings_from_queue(msg: Message) -> list[Reading]:
    """One Reading per approach. ASSUMPTION: queue length of an approach = its longest lane
    queue, occupancy = mean of the lanes that report it, counts = sum over lanes."""
    body: QueueTelemetry = msg.body
    groups: dict[str, list] = {}
    for lane in body.lanes:
        groups.setdefault(arm_of(lane.approach), []).append(lane)
    out = []
    for arm, lanes in groups.items():
        occ = [lane.occupancy for lane in lanes if lane.occupancy is not None]
        counts = {
            k: sum(getattr(lane.counts, k) or 0 for lane in lanes if lane.counts) for k in _CLASSES
        }
        out.append(
            Reading(
                ts=msg.env.timestamp,
                intersection_id=body.intersection_id,
                approach=arm,
                queue_length_m=max(lane.queue_length_m for lane in lanes),
                occupancy_pct=round(100 * sum(occ) / len(occ), 1) if occ else 0.0,
                vehicle_counts=counts,
                inference_ms=body.inference_latency_ms,
            )
        )
    return out


def event_from_request(msg: Message) -> EmergencyEvent:
    req: EmergencyRequest = msg.body
    route = [r.root for r in req.route_intersection_ids or []]
    if not route and req.approaching_intersection_id:
        route = [req.approaching_intersection_id]
    return EmergencyEvent(
        ts=msg.env.timestamp,
        request_id=str(req.request_id),
        vehicle_id=req.vehicle_id,
        kind="fire" if req.vehicle_type == "fire_truck" else "ambulance",
        lat=req.position.lat if req.position else None,
        lon=req.position.lon if req.position else None,
        next_intersections=route,
        active=req.request_type != "cancel",
    )
