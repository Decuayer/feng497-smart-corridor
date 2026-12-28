from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, model_validator


class ClassMap(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    coco: dict[str, str]
    project: list[str]

    @model_validator(mode="after")
    def _known(self) -> "ClassMap":
        if unknown := set(self.coco.values()) - set(self.project):
            raise ValueError(f"class_map maps to unknown project classes: {sorted(unknown)}")
        return self

    @classmethod
    def load(cls, path: Path) -> "ClassMap":
        return cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))

    @property
    def supports(self) -> list[str]:
        """Project classes the model can see at all."""
        return [c for c in self.project if c in self.coco.values()]

    def counts(self, classes: list[str]) -> dict[str, int | None]:
        """Per project class; None for a class the model cannot detect (not the same as 0)."""
        counts: dict[str, int | None] = {
            c: (0 if c in self.supports else None) for c in self.project
        }
        for name in classes:
            counts[name] += 1
        return counts
