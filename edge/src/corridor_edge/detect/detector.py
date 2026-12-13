"""Detectors. Each returns project-class detections for a batch of BGR images.

YoloDetector needs the optional extra (`pip install -e ".[yolo]"`; Ultralytics is AGPL-3.0).
StubDetector is deterministic and needs nothing: for tests and dry runs.
"""

import hashlib
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .classes import ClassMap

log = logging.getLogger("corridor_edge.detect")


class ModelSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["yolo", "stub"] = "yolo"
    # A bare name is looked for in edge/models/ (gitignored) and downloaded there if missing.
    weights: str = "yolov8n.pt"
    device: Literal["auto", "cpu", "cuda", "mps"] = "auto"
    # MARL training shares the machine: few threads by default.
    threads: int = Field(2, ge=1)
    imgsz: int = Field(640, ge=32)
    conf: float = Field(0.25, gt=0, lt=1)
    batch_size: int = Field(4, ge=1)
    max_frame_age_s: float = Field(2.0, gt=0, description="older pictures are not analysed")
    stub_delay_s: float = Field(0.0, ge=0, description="stub only: simulated inference time")


@dataclass(frozen=True)
class Detection:
    cls: str  # project class
    conf: float
    xyxy: tuple[float, float, float, float]  # pixels of the original picture


class Detector(Protocol):
    name: str
    device: str
    weights_hash: str | None

    def predict(self, images: list[np.ndarray]) -> list[list[Detection]]: ...


class StubDetector:
    """One car per 64 grey levels of mean brightness, plus a bus on bright pictures."""

    name, device, weights_hash = "stub", "cpu", None

    def __init__(self, delay_s: float = 0.0) -> None:
        self.delay_s = delay_s

    def predict(self, images: list[np.ndarray]) -> list[list[Detection]]:
        time.sleep(self.delay_s * len(images))
        out = []
        for image in images:
            h, w = image.shape[:2]
            level = int(image.mean())
            boxes = [
                Detection("car", 0.9, (10.0 * k, h / 2, 10.0 * k + 30, h / 2 + 20))
                for k in range(level // 64)
            ]
            if level >= 128:
                boxes.append(Detection("bus", 0.8, (w / 2, 10.0, w / 2 + 60, 50.0)))
            out.append(boxes)
        return out


def pick_device(wanted: str) -> str:
    import torch

    if wanted != "auto":
        return wanted
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()[:16]


class YoloDetector:
    def __init__(self, settings: ModelSettings, classes: ClassMap, models_dir: Path) -> None:
        try:
            import torch
            from ultralytics import YOLO
        except ImportError as exc:
            raise RuntimeError(
                'YOLO needs the optional extra: pip install -e ".[yolo]" (or use model.kind: stub)'
            ) from exc
        torch.set_num_threads(settings.threads)
        weights = Path(settings.weights)
        if not weights.is_absolute() and weights.parent == Path("."):
            weights = models_dir / weights
        if not weights.exists():
            from ultralytics.utils.downloads import attempt_download_asset

            weights.parent.mkdir(parents=True, exist_ok=True)
            log.info("downloading %s", weights.name)
            attempt_download_asset(str(weights))
        self.settings = settings
        self.device = pick_device(settings.device)
        self.model = YOLO(str(weights))
        self.name = weights.stem
        self.weights_hash = file_hash(weights)
        names = self.model.names  # COCO id -> name
        self._project = {i: classes.coco[n] for i, n in names.items() if n in classes.coco}
        self.predict([np.zeros((480, 800, 3), np.uint8)])  # warm-up: first call is slow
        log.info("%s on %s, %d torch threads", self.name, self.device, settings.threads)

    def predict(self, images: list[np.ndarray]) -> list[list[Detection]]:
        results = self.model.predict(
            images,
            imgsz=self.settings.imgsz,
            conf=self.settings.conf,
            device=self.device,
            classes=list(self._project),
            verbose=False,
        )
        out = []
        for r in results:
            boxes = r.boxes
            cls = boxes.cls.cpu().numpy().astype(int)
            conf = boxes.conf.cpu().numpy()
            xyxy = boxes.xyxy.cpu().numpy()
            out.append(
                [
                    Detection(self._project[c], round(float(p), 3), tuple(map(float, b)))
                    for c, p, b in zip(cls, conf, xyxy, strict=True)
                ]
            )
        return out


def make_detector(settings: ModelSettings, classes: ClassMap, models_dir: Path) -> Detector:
    if settings.kind == "stub":
        return StubDetector(settings.stub_delay_s)
    return YoloDetector(settings, classes, models_dir)
