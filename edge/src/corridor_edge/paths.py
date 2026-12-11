"""Default file locations. The package is used from a repository checkout."""

from pathlib import Path

EDGE = Path(__file__).resolve().parents[2]
REPO = EDGE.parent

CAMERAS_XLSX = REPO / "data" / "raw" / "IZUM_Kamera_Listesi.xlsx"
INTERSECTIONS = REPO / "shared" / "contracts" / "intersections.yaml"

REGISTRY = EDGE / "configs" / "cameras.yaml"
STREAMS_LOCAL = EDGE / "configs" / "cameras.local.yaml"  # gitignored: stream URLs
CAMERA_STATE = EDGE / "configs" / "camera_state.local.yaml"  # gitignored
LIVE_CONFIG = EDGE / "configs" / "live.yaml"
PROBE_CONFIG = EDGE / "configs" / "probe.yaml"

PROBE_REPORTS = EDGE / "reports" / "probe"
PROBE_RAW = PROBE_REPORTS / "raw"  # gitignored
LAST_ROUND = PROBE_RAW / ".last_round"
THUMBNAILS = REPO / "data" / "raw" / "izum_thumbnails"  # gitignored
