"""Nihat's camera workbook -> registry. Deterministic: same workbook, same bytes."""

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .mapping import PilotArea, link_camera
from .models import Camera, LocalStreams, ManualStatus, Registry, StreamRef
from .text import slugify, to_ascii

SHEET = "Kameralar"
HEADER_ROW = 8
COLUMNS = (
    "Kamera adı",
    "Enlem",
    "Boylam",
    "Yayın durumu",
    "Yayın adresi (src)",
    "Kontrol tarihi",
    "Not",
)
STATUS = {
    "yayin acildi": ManualStatus.OPENED,
    "goruntu sabit": ManualStatus.FROZEN,
    "yayin acilmadi": ManualStatus.NOT_OPENED,
    "haritada bulunamadi": ManualStatus.NOT_ON_MAP,
    "kontrol edilmedi": ManualStatus.UNCHECKED,
}
# Phrase in the note -> tag
NOTE_TAGS = {"goruntu kotu": "poor_quality", "yola bakmiyor": "not_road_facing"}
_UUID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)


class ImportFailed(ValueError):
    """The workbook does not look like the camera list."""


@dataclass
class ImportResult:
    registry: Registry
    streams: LocalStreams
    duplicate_streams: list[list[str]] = field(default_factory=list)
    missing_coordinates: list[str] = field(default_factory=list)
    missing_urls: list[str] = field(default_factory=list)
    renamed_ids: list[str] = field(default_factory=list)


def _text(value: object) -> str | None:
    text = " ".join(str(value).split()) if value is not None else ""
    return text or None


def _date(value: object) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    return value if isinstance(value, date) else None


def _number(value: object, row: int, column: str) -> float | None:
    if value is None or not str(value).strip():
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        raise ImportFailed(f"row {row}: {column} is not a number: {value!r}") from None


def _read_rows(path: Path) -> list[tuple[int, tuple]]:
    try:
        book = load_workbook(path, data_only=True)
    except (InvalidFileException, BadZipFile, KeyError) as exc:
        raise ImportFailed(f"{path} is not a readable xlsx file: {exc}") from exc
    if SHEET not in book.sheetnames:
        raise ImportFailed(f"sheet {SHEET!r} not found; sheets: {book.sheetnames}")
    sheet = book[SHEET]
    cells = {"min_col": 2, "max_col": 1 + len(COLUMNS), "values_only": True}
    header = next(sheet.iter_rows(min_row=HEADER_ROW, max_row=HEADER_ROW, **cells))
    if tuple(_text(h) for h in header) != COLUMNS:
        raise ImportFailed(f"row {HEADER_ROW}: expected {COLUMNS}, found {header}")
    rows = enumerate(sheet.iter_rows(min_row=HEADER_ROW + 1, **cells), HEADER_ROW + 1)
    return [(n, r) for n, r in rows if any(_text(v) for v in r)]


def import_cameras(path: Path, area: PilotArea) -> ImportResult:
    entries, refs = [], {}
    renamed: list[str] = []
    seen: dict[str, int] = defaultdict(int)
    for n, (name, lat, lon, status, url, checked, note) in _read_rows(path):
        name, status, url, note = _text(name), _text(status), _text(url), _text(note)
        if not name:
            raise ImportFailed(f"row {n}: camera without a name")
        manual = STATUS.get(to_ascii(status or "").lower())
        if manual is None:
            raise ImportFailed(f"row {n} ({name}): unknown status {status!r}")
        camera_id = slugify(name)
        seen[camera_id] += 1
        if seen[camera_id] > 1:  # two cameras with one name: number them in workbook order
            camera_id = f"{camera_id}-{seen[camera_id]}"
            renamed.append(camera_id)
        lat, lon = _number(lat, n, "Enlem"), _number(lon, n, "Boylam")
        if lat is None or lon is None:
            lat = lon = None
        if url:
            parts = urlsplit(url)
            if parts.scheme not in ("http", "https") or not parts.netloc:
                raise ImportFailed(f"row {n} ({name}): not a stream URL")
            uuid = _UUID.search(url)
            refs[camera_id] = StreamRef(
                stream_url=url, stream_uuid=uuid.group().lower() if uuid else None
            )
        entries.append((camera_id, name, lat, lon, manual, note, _date(checked)))

    groups: dict[str, list[str]] = defaultdict(list)
    for camera_id, ref in refs.items():
        groups[ref.stream_uuid or ref.stream_url].append(camera_id)
    shared = {i: sorted(set(g) - {i}) for g in groups.values() if len(g) > 1 for i in g}

    cameras = []
    for camera_id, name, lat, lon, manual, note, checked in sorted(entries):
        link = link_camera(camera_id, lat, lon, area)
        plain_note = to_ascii(note or "").lower()
        tags = {tag for phrase, tag in NOTE_TAGS.items() if phrase in plain_note}
        if link:
            tags.add("pilot")
        if lat is not None and area.contains(lat, lon):
            tags.add("corridor_bbox")
        cameras.append(
            Camera(
                id=camera_id,
                name=name,
                lat=lat,
                lon=lon,
                has_stream=camera_id in refs,
                shares_stream_with=shared.get(camera_id, []),
                manual_status=manual,
                manual_note=note,
                checked_at=checked,
                tags=sorted(tags),
                intersection=link,
                enabled=camera_id in refs,
            )
        )
    return ImportResult(
        registry=Registry(cameras=cameras),
        streams=LocalStreams(streams=dict(sorted(refs.items()))),
        duplicate_streams=sorted(sorted(g) for g in groups.values() if len(g) > 1),
        missing_coordinates=[c.id for c in cameras if c.lat is None],
        missing_urls=[c.id for c in cameras if not c.has_stream],
        renamed_ids=renamed,
    )
