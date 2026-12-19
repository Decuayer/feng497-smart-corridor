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


class ExtraModel(BaseModel):
    """A second model that only adds classes the main model cannot see (e.g. ambulance)."""

    model_config = ConfigDict(extra="forbid")

    weights: str
    class_map: str
    classes: list[str] = Field(min_length=1)


class ModelSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["yolo", "stub"] = "yolo"
    # A bare name is looked for in edge/models/ (gitignored) and downloaded there if missing.
    weights: str = "yolov8n.pt"
    # Inference runtime. pytorch: the .pt file; onnx/coreml/tensorrt: the exported file next
    # to it (.onnx, .mlpackage, .engine; edge/scripts/detection/export.py, trt_build.py).
    # tensorrt needs CUDA (Jetson): pending hardware, never selected automatically.
    runtime: Literal["pytorch", "onnx", "coreml", "tensorrt"] = "pytorch"
    # Model class -> project class map; None = configs/class_map.yaml (COCO weights).
    # Fine-tuned weights: configs/detection/class_map_izmir_v1.yaml.
    class_map: str | None = None
    # Per-class model choice: the main model keeps every class it knows, so counting never
    # depends on the second one. None = main model only (the default, and the cheaper one).
    extra: ExtraModel | None = None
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


RUNTIME_SUFFIX = {"pytorch": ".pt", "onnx": ".onnx", "coreml": ".mlpackage", "tensorrt": ".engine"}


def runtime_weights(weights: Path, runtime: str) -> Path:
    """The file of `runtime` for `weights` (same stem, runtime suffix)."""
    return weights.with_suffix(RUNTIME_SUFFIX[runtime])


def runtime_device(runtime: str, wanted: str) -> str:
    """Device for ultralytics per runtime. Exported runtimes choose their own accelerator:
    ONNX Runtime and CoreML get "cpu" (CoreML still uses the GPU/ANE itself), TensorRT "cuda"."""
    if runtime == "tensorrt":
        if wanted not in ("auto", "cuda"):
            raise ValueError("runtime tensorrt needs device cuda (Jetson)")
        return "cuda"
    if runtime in ("onnx", "coreml"):
        return "cpu"
    return pick_device(wanted)


def _class_map(name: str | None, default: Path) -> ClassMap:
    path = Path(name) if name else default
    if not path.is_absolute() and not path.exists():
        path = default.parent / path
    return ClassMap.load(path)


def load_class_map(settings: "ModelSettings", default: Path) -> ClassMap:
    """Class map of the main model, plus the classes a second model adds."""
    main = _class_map(settings.class_map, default)
    if settings.extra is None:
        return main
    wanted = set(settings.extra.classes)
    if known := wanted & set(main.supports):
        raise ValueError(f"the main model already sees {sorted(known)}: extra may only add classes")
    second = _class_map(settings.extra.class_map, default)
    if missing := wanted - set(second.supports):
        raise ValueError(f"the extra model does not support {sorted(missing)}")
    added = {n: c for n, c in second.coco.items() if c in wanted}
    return ClassMap(coco=main.coco | added, project=main.project)


def covered(main: np.ndarray, extra: np.ndarray, iou: float = 0.6) -> np.ndarray:
    """Which `main` boxes (n, 4 xyxy) show the same vehicle as one of the `extra` boxes."""
    if not len(main) or not len(extra):
        return np.zeros(len(main), bool)
    tl = np.maximum(main[:, None, :2], extra[None, :, :2])
    br = np.minimum(main[:, None, 2:], extra[None, :, 2:])
    inter = np.prod(np.clip(br - tl, 0, None), axis=2)
    area_m, area_e = (np.prod(b[:, 2:] - b[:, :2], axis=1) for b in (main, extra))
    return (inter / (area_m[:, None] + area_e[None, :] - inter + 1e-9) >= iou).any(axis=1)


def merge(main: list[Detection], extra: list[Detection]) -> list[Detection]:
    """One box per vehicle: an extra detection replaces the main model's box of that vehicle."""
    boxes = [np.array([d.xyxy for d in ds], float).reshape(-1, 4) for ds in (main, extra)]
    drop = covered(*boxes)
    return [d for d, gone in zip(main, drop, strict=True) if not gone] + extra


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()[:16]


def _dir_hash(path: Path) -> str:
    """Hash of a model directory (CoreML .mlpackage) over its files in a stable order."""
    digest = hashlib.sha256()
    for f in sorted(p for p in path.rglob("*") if p.is_file()):
        digest.update(f.relative_to(path).as_posix().encode())
        digest.update(f.read_bytes())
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
        if settings.runtime != "pytorch":
            weights = runtime_weights(weights, settings.runtime)
            if not weights.exists():
                raise RuntimeError(
                    f"{weights.name} missing: export it first (edge/scripts/detection/export.py; "
                    "TensorRT: trt_build.py on the Jetson)"
                )
        if not weights.exists():
            from ultralytics.utils.downloads import attempt_download_asset

            weights.parent.mkdir(parents=True, exist_ok=True)
            log.info("downloading %s", weights.name)
            attempt_download_asset(str(weights))
        self.settings = settings
        self.device = runtime_device(settings.runtime, settings.device)
        self.model = YOLO(str(weights), task="detect")
        self.name = weights.stem if settings.runtime == "pytorch" else weights.name
        self.weights_hash = file_hash(weights) if weights.is_file() else _dir_hash(weights)
        # everything that changes the boxes: cached detections are only valid for this key
        self.cache_key = f"{self.weights_hash}@{settings.imgsz}/{settings.conf}"
        names = self.model.names  # model id -> name (COCO or the fine-tuned project names)
        self._project = {i: classes.coco[n] for i, n in names.items() if n in classes.coco}
        self.predict([np.zeros((480, 800, 3), np.uint8)])  # warm-up: first call is slow
        log.info("%s (%s) on %s, %d torch threads", self.name, settings.runtime, self.device,
                 settings.threads)  # fmt: skip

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


class CombinedDetector:
    """Main model for every class it knows, second model only for the classes it adds."""

    def __init__(self, main: Detector, extra: Detector, classes: list[str]) -> None:
        self.main, self.extra, self.classes = main, extra, frozenset(classes)
        self.device = main.device
        self.name = f"{main.name}+{extra.name}"
        self.weights_hash = f"{main.weights_hash}+{extra.weights_hash}"
        keys = [getattr(d, "cache_key", d.weights_hash) for d in (main, extra)]
        self.cache_key = "+".join([*map(str, keys), *sorted(self.classes)])

    def predict(self, images: list[np.ndarray]) -> list[list[Detection]]:
        return [
            merge(m, [d for d in e if d.cls in self.classes])
            for m, e in zip(self.main.predict(images), self.extra.predict(images), strict=True)
        ]


def make_detector(settings: ModelSettings, classes: ClassMap, models_dir: Path) -> Detector:
    if settings.kind == "stub":
        return StubDetector(settings.stub_delay_s)
    main = YoloDetector(settings, classes, models_dir)
    if settings.extra is None:
        return main
    second = settings.model_copy(update={"weights": settings.extra.weights, "extra": None})
    only = {n: c for n, c in classes.coco.items() if c in settings.extra.classes}
    return CombinedDetector(
        main,
        YoloDetector(second, ClassMap(coco=only, project=classes.project), models_dir),
        settings.extra.classes,
    )
