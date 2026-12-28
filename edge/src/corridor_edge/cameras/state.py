"""Which cameras this machine found disabled or silent (configs/camera_state.local.yaml).

Local and gitignored: it is a measurement, not a property of the camera. `import-cameras` never
touches it.
"""

from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path

import yaml
from pydantic import Field, ValidationError

from .models import Strict
from .registry import RegistryError

RECHECK_AFTER = timedelta(days=1)
NO_REPLIES_UNTIL_DISABLED = 2
HEADER = (
    "# LOCAL ONLY, gitignored. Written by the probe. Delete an entry to try that camera again.\n"
)


class Outcome(str, Enum):
    WORKS = "works"
    CHANNEL_DISABLED = "channel_disabled"  # the server's own message
    NO_REPLY = "no_reply"


class CameraState(Strict):
    disabled: bool = False
    reason: Outcome
    no_replies: int = Field(0, ge=0)
    last_checked: datetime


class CameraStates(Strict):
    version: int = 1
    cameras: dict[str, CameraState] = Field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "CameraStates":
        if not path.exists():
            return cls()
        try:
            return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
        except (ValidationError, yaml.YAMLError) as exc:
            raise RegistryError(f"{path} is not valid: {exc}") from exc

    def save(self, path: Path) -> None:
        body = yaml.safe_dump(self.model_dump(mode="json"), sort_keys=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(HEADER + body, encoding="utf-8", newline="\n")
        temporary.replace(path)  # never a half-written file

    def note(self, camera_id: str, outcome: Outcome, now: datetime) -> None:
        old = self.cameras.get(camera_id)
        silent = (old.no_replies if old else 0) + 1 if outcome is Outcome.NO_REPLY else 0
        self.cameras[camera_id] = CameraState(
            disabled=outcome is Outcome.CHANNEL_DISABLED or silent >= NO_REPLIES_UNTIL_DISABLED,
            reason=outcome,
            no_replies=silent,
            last_checked=now,
        )

    def skip(self, camera_id: str, now: datetime) -> bool:
        """True for a disabled camera that was checked during the last day."""
        state = self.cameras.get(camera_id)
        return bool(state and state.disabled and now - state.last_checked < RECHECK_AFTER)
