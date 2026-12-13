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
CAMERA_REVIEW = EDGE / "configs" / "camera_review.yaml"
ROI = EDGE / "configs" / "roi"  # committed: lane polygons per camera
PROBE_CONFIG = EDGE / "configs" / "probe.yaml"

PROBE_REPORTS = EDGE / "reports" / "probe"
PROBE_RAW = PROBE_REPORTS / "raw"  # gitignored
LAST_ROUND = PROBE_RAW / ".last_round"
# Message schemas (DRAFT v0.2): envelope + camera_observation / camera_health payloads.
CONTRACT_SCHEMAS = REPO / "shared" / "contracts" / "schemas" / "v0.2"
CLASS_MAP = EDGE / "configs" / "class_map.yaml"
MODELS = EDGE / "models"  # weights; *.pt is gitignored
TELEMETRY = REPO / "data" / "raw" / "edge_telemetry"  # gitignored
DROP_LOG = TELEMETRY / "drops.jsonl"  # gitignored: every server-side drop of a live run
FRAMES = REPO / "data" / "raw" / "izum_frames"  # gitignored: recorder output
SNAPSHOTS = REPO / "data" / "raw" / "izum_snapshots"  # gitignored
ANNOTATED = REPO / "data" / "raw" / "izum_annotated"  # gitignored: people, plates
THUMBNAILS = REPO / "data" / "raw" / "izum_thumbnails"  # gitignored
