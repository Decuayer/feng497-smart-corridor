"""Local thumbnails and one contact sheet. They can show people and licence plates: both are
written to a gitignored folder and must never be committed."""

from pathlib import Path

import cv2
import numpy as np

from corridor_edge.cameras.mapping import PilotArea
from corridor_edge.cameras.models import Camera, Registry
from corridor_edge.cameras.text import to_ascii

THUMB_WIDTH = 480
CELL_W, CELL_H, TEXT_H = 480, 290, 78
COLUMNS = 6
WHITE, GREY, YELLOW = (255, 255, 255), (170, 170, 170), (80, 220, 255)


def save_thumbnail(image: np.ndarray, path: Path) -> None:
    height = max(1, round(image.shape[0] * THUMB_WIDTH / image.shape[1]))
    small = cv2.resize(image, (THUMB_WIDTH, height), interpolation=cv2.INTER_AREA)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), small, [cv2.IMWRITE_JPEG_QUALITY, 80]):
        raise OSError(f"could not write {path}")


def _order(camera: Camera, area: PilotArea) -> tuple:
    """Pilot cameras first, grouped by intersection, then the others by distance."""
    link = camera.intersection
    if link:
        return (0, link.id, link.distance_m, camera.id)
    if camera.lat is None:
        return (2, "", 0, camera.id)
    return (1, "", round(area.by_distance(camera.lat, camera.lon)[0][0]), camera.id)


def _nearest(camera: Camera, area: PilotArea) -> str:
    if camera.lat is None:
        return "no coordinates"
    distance, pilot = area.by_distance(camera.lat, camera.lon)[0]
    relation = camera.intersection.relation.upper() if camera.intersection else "nearest"
    return f"{relation}: {pilot.id} {distance:.0f} m"


def _cell(image: np.ndarray, lines: list[tuple[str, tuple]]) -> np.ndarray:
    cell = np.zeros((CELL_H + TEXT_H, CELL_W, 3), np.uint8)
    scale = min((CELL_W - 8) / image.shape[1], CELL_H / image.shape[0])
    small = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    h, w = small.shape[:2]
    x = (CELL_W - w) // 2
    cell[:h, x : x + w] = small
    for k, (text, colour) in enumerate(lines):
        at = (8, CELL_H + 20 + 24 * k)
        cv2.putText(cell, text[:52], at, cv2.FONT_HERSHEY_SIMPLEX, 0.52, colour, 1, cv2.LINE_AA)
    return cell


def contact_sheet(registry: Registry, area: PilotArea, folder: Path, out: Path) -> int:
    """One labelled cell per camera with a thumbnail. A shared stream appears once per camera."""
    cells = []
    for camera in sorted(registry.cameras, key=lambda c: _order(c, area)):
        owner = next(
            (i for i in [camera.id, *camera.shares_stream_with] if (folder / f"{i}.jpg").exists()),
            None,
        )
        image = cv2.imread(str(folder / f"{owner}.jpg")) if owner else None
        if image is None:
            continue
        name = to_ascii(camera.name)  # OpenCV fonts have no Turkish letters
        if camera.shares_stream_with:
            name += f"  = {', '.join(camera.shares_stream_with)}"
        label = _nearest(camera, area)
        colour = YELLOW if camera.intersection else GREY
        cells.append(_cell(image, [(camera.id, WHITE), (name, WHITE), (label, colour)]))
    if not cells:
        raise ValueError(f"no thumbnails in {folder}")
    while len(cells) % COLUMNS:
        cells.append(np.zeros_like(cells[0]))
    rows = [np.hstack(cells[i : i + COLUMNS]) for i in range(0, len(cells), COLUMNS)]
    out.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(out), np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 85]):
        raise OSError(f"could not write {out}")
    return sum(1 for c in cells if c.any())
