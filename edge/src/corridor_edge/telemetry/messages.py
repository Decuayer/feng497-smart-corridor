import json
import uuid
from datetime import datetime, timezone
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from corridor_edge import paths
from corridor_edge.cameras.models import Camera
from corridor_edge.detect.classes import ClassMap
from corridor_edge.detect.detector import Detection, Detector, ModelSettings
from corridor_edge.health.machine import Change, HealthMachine
from corridor_edge.ingest.slots import Frame

VERSION = "0.1.0-draft"
SENDER = "edge-live"


def iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@cache
def validator(kind: str) -> Draft202012Validator:
    schema = json.loads((paths.EDGE_CONTRACTS / f"{kind}.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate(message: dict) -> None:
    """Raises ValueError with every problem."""
    errors = sorted(validator(message["type"]).iter_errors(message), key=lambda e: e.path)
    if errors:
        where = lambda e: "/".join(map(str, e.absolute_path)) or "(root)"  # noqa: E731
        raise ValueError("; ".join(f"{where(e)}: {e.message}" for e in errors))


def envelope(kind: str, payload: dict) -> dict:
    message_id = str(uuid.uuid4())
    return {
        "message_id": message_id,
        "schema_version": VERSION,
        "type": kind,
        "source": SENDER,
        "timestamp": iso(datetime.now(timezone.utc)),
        "correlation_id": message_id,
        "payload": payload,
    }


def camera_part(camera_ids: list[str], cameras: dict[str, Camera]) -> dict:
    link = cameras[camera_ids[0]].intersection if camera_ids[0] in cameras else None
    return {
        "source": "live_izum",
        "camera_id": camera_ids[0],
        "camera_ids": camera_ids,
        "intersection": link
        and {
            "id": link.id,
            "relation": link.relation,
            "distance_m": link.distance_m,
            "needs_manual_verification": link.needs_manual_verification,
        },
    }


class Messages:
    def __init__(
        self,
        cameras: dict[str, Camera],
        groups: dict[str, list[str]],  # stream id -> all its camera ids
        classes: ClassMap,
        detector: Detector,
        model: ModelSettings,
    ) -> None:
        self.cameras, self.groups, self.classes = cameras, groups, classes
        self.model = {
            "name": detector.name,
            "weights_hash": detector.weights_hash,
            "supports": classes.supports,
            "device": detector.device,
            "imgsz": model.imgsz,
            "conf": model.conf,
        }

    def observation(
        self,
        frame: Frame,
        detections: list[Detection],
        inference_ms: float,
        health: HealthMachine,
        lanes: list[dict] | None = None,
    ) -> dict:
        now = datetime.now(timezone.utc)
        payload = camera_part(self.groups[frame.camera_id], self.cameras) | {
            "frame_captured_at": iso(frame.captured_at),
            "frame_age_ms": max(0, round((now - frame.captured_at).total_seconds() * 1000)),
            "health": {
                "state": health.state.value,
                "fps": round(health.fps, 2),
                "availability": round(health.availability, 4),
            },
            "counts_by_class": self.classes.counts([d.cls for d in detections]),
            "detections": [
                {"cls": d.cls, "conf": d.conf, "xyxy": [round(v, 1) for v in d.xyxy]}
                for d in detections
            ],
            "lanes": lanes or [],
            "model": self.model,
            "timing": {"inference_ms": round(inference_ms, 1)},
        }
        return envelope("camera_observation", payload)

    def health(self, change: Change, health: HealthMachine) -> dict:
        age = health.frame_age_s
        payload = camera_part(self.groups[change.camera_id], self.cameras) | {
            "state": change.new.value,
            "previous": change.old.value,
            "reason": change.reason,
            "availability": round(health.availability, 4),
            "frame_age_s": None if age is None else round(age, 1),
        }
        return envelope("camera_health", payload)


def topic(prefix: str, message: dict) -> str:
    kind = {"camera_observation": "observation", "camera_health": "health"}[message["type"]]
    return f"{prefix}/edge/cameras/{message['payload']['camera_id']}/{kind}"


def jsonl_path(directory: Path, message: dict) -> Path:
    return directory / f"{message['timestamp'][:10]}.jsonl"
