"""The simulators are tested against the real backend code, without a broker."""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "integration"), str(ROOT / "backend")]
os.environ["V2I_KEYS"] = f"ambulance-sim-01:{'a1' * 32};firetruck-sim-01:{'b2' * 32}"
