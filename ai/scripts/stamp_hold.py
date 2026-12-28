"""Write the hold of a training run into its checkpoints, for runs started before train.py did it.

    python ai/scripts/stamp_hold.py ai/checkpoints/s3_hold20/izmir_twin_v2_pm_peak_100/v2_seed0

The value comes from the config.yaml that the run itself saved, never from the command line. A
checkpoint that already carries another value is an error. The weights are not changed.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import torch
import yaml


def stamp(ckpt_dir: Path, run_dir: Path) -> int:
    cfg = yaml.safe_load((run_dir / "config.yaml").read_text("utf-8"))
    hold = int(cfg["env"].get("hold_s", 0))
    for path in sorted(ckpt_dir.glob("model_*.pt")):
        data = torch.load(path, map_location="cpu", weights_only=True)
        if data.get("hold_s", hold) != hold:
            raise ValueError(f"{path} says hold {data['hold_s']} s, its run says {hold} s")
        data["hold_s"] = hold
        tmp = path.with_suffix(".tmp")
        torch.save(data, tmp)
        os.replace(tmp, path)
    return hold


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "checkpoints", nargs="+", type=Path, help="ai/checkpoints/<name>/<fixture>/<run>"
    )
    for d in ap.parse_args().checkpoints:
        root = d.resolve().parents[3]  # ai/
        print(
            d, "hold", stamp(d, root / "runs" / d.resolve().relative_to(root / "checkpoints")), "s"
        )


if __name__ == "__main__":
    main()
