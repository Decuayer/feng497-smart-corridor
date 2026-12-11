"""Raw results of one run: <run>/meta.json and <run>/rounds.jsonl (append-only)."""

import json
import os
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ValidationError

from corridor_edge.stream.failure import BLOCKED_STATUS

from .models import ProbeRecord, RoundRecord


class RunMeta(BaseModel):
    run_id: str
    rounds: int
    repeat_every_s: float | None = None


class AlreadyRunning(RuntimeError):
    pass


@contextmanager
def single_instance(path: Path):
    """The lock belongs to the open file, so it also disappears when the process is killed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise AlreadyRunning(f"another probe is running (lock: {path})") from None
        yield


@dataclass
class RunStore:
    folder: Path
    records: list[ProbeRecord] = field(default_factory=list)
    rounds: list[RoundRecord] = field(default_factory=list)

    @property
    def _jsonl(self) -> Path:
        return self.folder / "rounds.jsonl"

    @property
    def _meta(self) -> Path:
        return self.folder / "meta.json"

    def load(self) -> "RunStore":
        self.records, self.rounds = [], []
        if self._jsonl.exists():
            for line in self._jsonl.read_text(encoding="utf-8").splitlines():
                try:
                    doc = json.loads(line)
                    if doc.pop("type") == "round":
                        self.rounds.append(RoundRecord.model_validate(doc))
                    else:
                        self.records.append(ProbeRecord.model_validate(doc))
                except (json.JSONDecodeError, ValidationError, KeyError):
                    continue  # the line that was being written when the process was killed
        return self

    def meta(self) -> RunMeta | None:
        if not self._meta.exists():
            return None
        return RunMeta.model_validate_json(self._meta.read_text(encoding="utf-8"))

    def start(self, meta: RunMeta) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self._meta.write_text(meta.model_dump_json(indent=2), encoding="utf-8")
        if self._jsonl.exists() and not self._jsonl.read_bytes().endswith(b"\n"):
            with self._jsonl.open("ab") as f:  # close a line cut off by a kill
                f.write(b"\n")

    def append(self, item: ProbeRecord | RoundRecord) -> None:
        kind = "round" if isinstance(item, RoundRecord) else "probe"
        (self.rounds if kind == "round" else self.records).append(item)
        line = json.dumps({"type": kind, **item.model_dump(mode="json")})
        with self._jsonl.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def complete_records(self) -> list[ProbeRecord]:
        """Last result per stream and complete round. Interrupted rounds are left out."""
        doubtful = {(r.round, c) for r in self.rounds for c in r.inconclusive}
        latest = {
            (r.round, tuple(r.camera_ids)): r
            for r in self.records
            if r.round in {r.round for r in self.rounds}
        }
        # Failures that led to a stop may have been the server's: they say nothing about a camera.
        return [
            (
                r.model_copy(update={"conclusive": False})
                if r.conclusive and doubtful & {(r.round, c) for c in r.camera_ids}
                else r
            )
            for r in latest.values()
        ]

    def blocked(self) -> set[str]:
        """Cameras that answered 403 or 429 at any time in this run, interrupted rounds too."""
        return {i for r in self.records if r.http_status in BLOCKED_STATUS for i in r.camera_ids}
