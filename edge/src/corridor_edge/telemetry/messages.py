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

VERSION = "0.2.0"  # shared/contracts/schemas/v0.2 (DRAFT)
SENDER = "edge-live"
KINDS = ("camera_observation", "camera_health")


def iso(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@cache
def validator(name: str) -> Draft202012Validator:
    """`envelope` or a payload type, from the shared v0.2 schemas."""
    schema = json.loads((paths.CONTRACT_SCHEMAS / f"{name}.schema.json").read_text("utf-8"))
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate(message: dict) -> None:
    """Envelope and payload against shared/contracts v0.2. Raises ValueError with every problem."""
    kind = message.get("type")
    if kind not in KINDS:
        raise ValueError(f"type: {kind!r} is not a camera message")
    found = [((), e) for e in validator("envelope").iter_errors(message)]
    if isinstance(message.get("payload"), dict):
        found += [(("payload",), e) for e in validator(kind).iter_errors(message["payload"])]
    # Every problem with its place in the whole message, e.g. payload/lanes/0/count.
    problems = sorted(("/".join(map(str, (*pre, *e.absolute_path))), e.message) for pre, e in found)
    if problems:
        raise ValueError("; ".join(f"{where or '(root)'}: {text}" for where, text in problems))


def envelope(kind: str, payload: dict, synthetic: bool = False) -> dict:
    message_id = str(uuid.uuid4())
    return {
        "message_id": message_id,
        "schema_version": VERSION,
        "type": kind,
        "source": SENDER,
        "timestamp": iso(datetime.now(timezone.utc)),
        "correlation_id": message_id,
        "synthetic": synthetic,
        "payload": payload,
    }


def camera_part(camera_ids: list[str], cameras: dict[str, Camera], synthetic: bool) -> dict:
    link = cameras[camera_ids[0]].intersection if camera_ids[0] in cameras else None
    return {
        "source": "synthetic" if synthetic else "live_izum",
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
        synthetic: bool = False,
    ) -> None:
        """synthetic=True for anything that is not a real IZUM picture (stub detector, fake
        server): both the envelope flag and payload.source say so."""
        self.cameras, self.groups, self.classes = cameras, groups, classes
        self.synthetic = synthetic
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
        stopped: int | None = None,
        sampling: dict | None = None,
        flow: dict | None = None,
    ) -> dict:
        """`stopped`: whole-picture estimate, None = unknown. `sampling`: {mode,
        expected_interval_s[, burst_frames]} (fleet); None leaves it out (an older edge).
        `flow`: a completed count bin (FlowEngine.completed), sent once."""
        now = datetime.now(timezone.utc)
        payload = camera_part(self.groups[frame.camera_id], self.cameras, self.synthetic) | {
            "frame_captured_at": iso(frame.captured_at),
            "frame_age_ms": max(0, round((now - frame.captured_at).total_seconds() * 1000)),
            "health": {
                "state": health.state.value,
                "fps": round(health.fps, 2),
                "availability": round(health.availability, 4),
            },
            "counts_by_class": self.classes.counts([d.cls for d in detections]),
            "stopped": stopped,
            "detections": [
                {"cls": d.cls, "conf": d.conf, "xyxy": [round(v, 1) for v in d.xyxy]}
                for d in detections
            ],
            "lanes": lanes or [],
            "model": self.model,
            "timing": {"inference_ms": round(inference_ms, 1)},
        }
        if sampling:
            payload["sampling"] = sampling
        if flow:
            payload["flow"] = flow
        return envelope("camera_observation", payload, self.synthetic)

    def health(self, change: Change, health: HealthMachine, sampling: dict | None = None) -> dict:
        age = health.frame_age_s
        payload = camera_part(self.groups[change.camera_id], self.cameras, self.synthetic) | {
            "state": change.new.value,
            "previous": change.old.value,
            "reason": change.reason,
            "availability": round(health.availability, 4),
            "frame_age_s": None if age is None else round(age, 1),
        }
        if sampling:
            payload["sampling"] = sampling
        return envelope("camera_health", payload, self.synthetic)


def topic(prefix: str, message: dict) -> str:
    kind = {"camera_observation": "observation", "camera_health": "health"}[message["type"]]
    return f"{prefix}/edge/cameras/{message['payload']['camera_id']}/{kind}"


def jsonl_path(directory: Path, message: dict) -> Path:
    return directory / f"{message['timestamp'][:10]}.jsonl"
