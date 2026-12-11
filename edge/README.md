# edge/: Edge vision and queue estimation

- **Owner:** Nihat Efe Kargı (EEE)
- **Status:** in progress (one prototype; live-vision package, milestone 2)

## Purpose

On-device vehicle detection and lane queue estimation. Input: 1920×1080 camera frames, downscaled to 640×640. Model: YOLOv8-nano with TensorRT FP16/INT8 on NVIDIA Jetson / Raspberry Pi. Classes: car, light commercial, bus, ambulance, fire truck. ROI-based lane queues in vehicles and metres. Target latency under 85 ms. Output: JSON telemetry over MQTT.

## Scope

**Belongs here:** the IZUM camera data pipeline, synthetic image generation, dataset tooling, YOLOv8-nano training/export, TensorRT deployment, ROI calibration and queue estimation, the edge MQTT publisher.

**Does not belong here:** backend services (`backend/`), signal control (`ai/`), V2I radio (`hardware/`).

## Current and planned contents

```
edge/
├── prototypes/
│   ├── izum_live_detection.py     # live IZUM stream + YOLOv8n vehicle counting
│   └── requirements-optional.txt  # optional, AGPL-3.0 (ultralytics)
├── data_pipeline/     # camera data collection, synthetic images, labelling
├── detection/         # YOLOv8-nano training, export, TensorRT engines
├── queue_estimation/  # ROI definitions, queue length (veh, m), occupancy
├── deploy/            # Jetson / Raspberry Pi deployment
└── tests/
```

### `prototypes/izum_live_detection.py`

*Initial prototype contributed by Demir Cücü.* It reads an MJPEG stream, runs YOLOv8n (COCO classes car, motorcycle, bus, truck), and shows the counts in an OpenCV window.

```bash
pip install -r edge/prototypes/requirements-optional.txt
cp .env.example .env    # set IZUM_STREAM_URL (and optionally EDGE_YOLO_WEIGHTS)
set -a; source .env; set +a
python edge/prototypes/izum_live_detection.py
```

- **Check IZUM's terms of use** before using any camera stream. The script does not impersonate a browser. Extra headers are optional (`IZUM_STREAM_USER_AGENT`, `IZUM_STREAM_REFERER`, empty by default). TLS verification is on unless `IZUM_STREAM_VERIFY_TLS=false`.
- Weights (`yolov8n.pt`) are never committed. Ultralytics downloads them on first use, or set `EDGE_YOLO_WEIGHTS`.
- The inference device is hard-coded to `"mps"` (Apple Silicon). Change it for other platforms.
- It uses COCO classes, not the project classes, and does not publish `queue_telemetry` yet.

## Live vision (`corridor_edge`)

*Started by Demir Cücü for handoff to Nihat.* A package that reads the public IZUM camera streams. Camera registry, probe and live ingestion (offline-tested only) exist; YOLO, telemetry, ROI and preview follow. Findings and design: [docs/live_vision.md](docs/live_vision.md).

### Setup

```bash
cd edge
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pip install -e . --no-deps
```

**OpenCV:** use `opencv-python` only (one virtualenv for everything; `roi-tool` needs its windows and ultralytics depends on it). Never install `opencv-python-headless` next to it: both write the same `cv2` folder. The package refuses to start when it finds it.

### Commands

Run them in `edge/`. They need Nihat's camera list at `data/raw/IZUM_Kamera_Listesi.xlsx`.

| Command | What it does |
|---|---|
| `.venv/bin/python -m corridor_edge import-cameras` | Writes `configs/cameras.yaml` (committed) and `configs/cameras.local.yaml` (stream URLs, gitignored) |
| `.venv/bin/python -m corridor_edge probe --save-thumbnails` | One round over every camera with a URL, plus local thumbnails and a contact sheet in `data/raw/izum_thumbnails/<run-id>/` |
| `scripts/probe_night.sh <run-id>` | 6 hours, one round per hour. The same command continues a stopped run. **Not approved yet: ask Demir** |
| `.venv/bin/python -m corridor_edge run` | Checks `configs/live.yaml` and lists the cameras (default: one stream on `tekel-meydani`). Only `--live` connects |
| `.venv/bin/python -m corridor_edge probe-summary --run-id <run-id>` | Writes `reports/probe/summary_<run-id>.md` and `.csv`, also for an unfinished run |
| `.venv/bin/python scripts/soak_offline.py --minutes 10` | Long run of the live supervisor against a fake server: memory, recovery, clean shutdown |
| `.venv/bin/python -m pytest tests` | Offline tests. `--run-live` (or `EDGE_RUN_LIVE=1`) also contacts one real camera |

### How the probe judges a camera

- **One connection at a time**, 10 s per camera, 5 s pause, at most one round per hour over all runs. With 4 connections the camera server dropped every stream about 5 times in 6 minutes on 2026-12-11; with one it did not in 8 minutes.
- One failing camera only marks that camera; the probe then checks `tekel-meydani` at once. Server-type failures on 2 cameras within 5 minutes stop the whole run, and those probes count as *inconclusive*.
- "Channel is disabled", or no reply twice in a row, marks a camera as disabled in `configs/camera_state.local.yaml` (gitignored). It is checked again after one day.
- `FROZEN` needs a still picture in two rounds in a row.
- After HTTP 403 or 429 a camera is not asked again in that run. 429 on three cameras stops the run.
- The first frame of a stream is a small preview (240×135) and is not used for the resolution.
- `no_reply` = an empty reply after 10 s or more, which is how an unreachable camera looked when checked by hand (one camera, 15 s).
- ASSUMPTION: the server's frame timestamps are UTC. They are about 52 s behind our clock; we do not know whether that is a delay or a wrong clock.

### Camera registry

- `manual_status` is Nihat's check by hand: a hint, not the truth.
- `intersection` is a **proposal from coordinates**: `own` within 60 m of the location in `shared/contracts/intersections.yaml`, `proxy` within 400 m. `name_match` says whether the camera is named after that intersection. Everything stays `needs_manual_verification: true` until Demir confirms the view.

### Data rules

- **The stream licence is unconfirmed.** The open-data licence (CC BY 4.0) covers the list of camera names and coordinates; the portal says nothing about the streams. Demir will contact İzBB (acikveri@bizizmir.com). Until then, stream URLs stay out of git.
- Camera names and coordinates: İzmir Büyükşehir Belediyesi, [Trafik Kameraları](https://acikveri.bizizmir.com/tr/dataset/trafik-kameralari), CC BY 4.0.
- Frames, thumbnails and the contact sheet can show people and licence plates. They stay in gitignored folders; never commit or share them.
- The camera server does not send its intermediate TLS certificate. The package ships that public certificate, so TLS verification stays on. It expires on 2027-11-02.

## Licensing

**Ultralytics YOLOv8 is AGPL-3.0.** It is an **optional** dependency of `edge/` only. Never vendor or bundle Ultralytics code or weights into this repository. Distributing a product that includes it requires AGPL-3.0 compliance or an Ultralytics enterprise licence.

## Interfaces

- **Produces:** [`queue_telemetry`](../shared/contracts/schemas/queue_telemetry.schema.json) on MQTT `izmir/corridor/v1/edge/{intersection_id}/queue` (DRAFT).
- **Open questions:** see [`docs/interfaces.md`](../docs/interfaces.md#open-questions-by-owner) (questions 4, 6 and 7), and where inference runs (edge vs. central; see [`docs/architecture/`](../docs/architecture/README.md#open-questions-on-the-architecture)).

## Setup, run, test

See [Live vision](#live-vision-corridor_edge) for the package and above for the prototype.
