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

*Started by Demir Cücü for handoff to Nihat.* A package that reads the public IZUM camera streams. Camera registry, probe, live ingestion, YOLOv8n detection, lane areas with queue estimates, DRAFT camera telemetry (JSONL, MQTT), a local preview and a frame recorder exist. Live use is limited to one camera until İzBB answers. Handoff: [For Nihat](#for-nihat-handoff). Findings and design: [docs/live_vision.md](docs/live_vision.md).

### Setup

```bash
cd edge
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pip install -e . --no-deps
.venv/bin/pip install -e ".[yolo]"   # real detection: Ultralytics + Torch (AGPL-3.0, large)
```

Without the `yolo` extra, use `model.kind: stub` (a fake detector for tests and dry runs). Weights go to `edge/models/` (gitignored) and are downloaded on first use.

**OpenCV:** use `opencv-python` only (one virtualenv for everything; `roi-tool` needs its windows and ultralytics depends on it). Never install `opencv-python-headless` next to it: both write the same `cv2` folder. The package refuses to start when it finds it.

### Commands

Run them in `edge/`. They need Nihat's camera list at `data/raw/IZUM_Kamera_Listesi.xlsx`.

| Command | What it does |
|---|---|
| `.venv/bin/python -m corridor_edge import-cameras` | Writes `configs/cameras.yaml` (committed) and `configs/cameras.local.yaml` (stream URLs, gitignored) |
| `.venv/bin/python -m corridor_edge probe --save-thumbnails` | One round over every camera with a URL, plus local thumbnails and a contact sheet in `data/raw/izum_thumbnails/<run-id>/` |
| `scripts/probe_night.sh <run-id>` | 6 hours, one round per hour. The same command continues a stopped run. **Not approved yet: ask Demir** |
| `.venv/bin/python -m corridor_edge run` | Checks `configs/live.yaml` and lists the cameras (default: one stream on `tekel-meydani`, 2 pictures/s to YOLO). Only `--live` connects. `--minutes 10` stops on its own; `--samples-every 30` saves annotated pictures to `data/raw/izum_annotated/` (local only) |
| `.venv/bin/python -m corridor_edge run --preview` | Also serves http://127.0.0.1:8090: annotated mosaic, health table, `/health` JSON (developer tool, local only) |
| `.venv/bin/python -m corridor_edge record --every 30` | Saves one picture per camera every 30 s plus `metadata_<date>.jsonl` to `data/raw/izum_frames/` (local only). Only `--live` connects. `--blur-plates-faces` is an interface that refuses to run until implemented |
| `.venv/bin/python -m corridor_edge roi-tool <camera_id> --image <picture> --drawn-on "<which>"` | Draw lanes, stop line and homography points on a local picture; writes `configs/roi/<camera_id>.yaml` ([help](configs/roi/README.md)) |
| `.venv/bin/python -m corridor_edge snapshot <camera_id>` | One full-size picture to `data/raw/izum_snapshots/` (local only). Only `--live` connects |
| `scripts/daytime_session.sh` | By hand, in daylight: snapshot of `tekel-meydani`, 90 s pause, 10-minute check with about 20 annotated pictures |
| `.venv/bin/python -m corridor_edge probe-summary --run-id <run-id>` | Writes `reports/probe/summary_<run-id>.md` and `.csv`, also for an unfinished run |
| `.venv/bin/python scripts/render_junction.py alsancak_station tekel-meydani --heading 35 --out ../data/raw/edge_review/alsancak_station_sumo.png` | The SUMO junction with edge ids, lane_map ids, turn directions and the camera's position and view, to check a camera's lane mapping |
| `.venv/bin/python scripts/soak_offline.py --minutes 60` | The whole pipeline (stub detector, lanes, JSONL, MQTT, preview, recorder) against a fake server with forced outages: memory, recovery, clean shutdown. Wall-clock length, progress in `OUT/soak.log`; `--tracemalloc` shows where the Python heap grows. Keep the lid open on long runs |
| `.venv/bin/python -m corridor_edge fleet-plan` | Writes `configs/fleet_plan.yaml` (committed): mode, priority tier and planned refresh interval per camera. `--check` fails when it is out of date |
| `.venv/bin/python -m corridor_edge fleet` | The camera fleet: every usable camera through one shared connection budget ([Camera fleet](#camera-fleet)). Only `--live` connects; `--minutes 15`, `--preview` (grid of all cameras on 127.0.0.1:8090) |
| `.venv/bin/python -m corridor_edge fleet-kill` | Kill switch: every live connection closes within 2 s. `--clear` removes the flag again |
| `.venv/bin/python -m corridor_edge probe ramp` | Ramp test for the connection budget: 1, 2, 3 connections, stops at the first counted drop, writes `reports/probe/ramp_<date>.md`. Only `--live` connects |
| `.venv/bin/python -m corridor_edge fleet-snapshots` | One daytime picture per camera to `data/raw/izum_snapshots/` for `roi-tool` (same budget and guards). Only `--live` connects |
| `.venv/bin/python scripts/pilot_candidates.py` | Pilot expansion analysis from OSM signals and the cameras: [reports/pilot_candidates/](reports/pilot_candidates/README.md). `--refresh` asks Overpass again |
| `.venv/bin/python -m corridor_edge record-flows --live --session <name>` | Flow recording of `tekel-meydani` at 8 pictures/s for vehicle counting (weekdays 09:00–17:00, ≤ 45 min per session, live-minute ledger, stops at the first counted drop); `scripts/record_flows.sh` runs the three daily sessions. Pictures stay in `data/raw/tekel_flows/` (local only). See [docs/flow_counting.md](docs/flow_counting.md) |
| `.venv/bin/python -m corridor_edge flows <session dir>` | Offline tracking and count lines: veh/h per lane and class in 1- and 5-min bins, crossings, summary |
| `.venv/bin/python -m pytest tests` | Offline tests. `--run-live` (or `EDGE_RUN_LIVE=1`) also contacts one real camera |

### Drawing lanes with roi-tool

1. **Get a daytime picture.** Either run `scripts/daytime_session.sh` (09:00 to 16:00). At the end it prints the snapshot path and the exact `roi-tool` command. Or use your own portal screenshot. Do not use the round-1 thumbnails: they were taken after sunset.
2. **Open the tool** in `edge/` (the session prints this line with the real path):

   ```bash
   .venv/bin/python -m corridor_edge roi-tool tekel-meydani --image <snapshot.jpg> --drawn-on "snapshot 2026-12-12 11:40"
   ```

   The terminal prints the controls and the lane ids that `lane_map.json` already has for the camera's intersection (for Alsancak Station: `north_east_2_1`, `south_west_1`, `west_1`, ...). Then a window opens. **Click into the window once** so it gets the keys.
3. **Draw in the window:**

   | Action | What it does |
   |---|---|
   | left click | add a corner to the current lane; go round the lane, 3 or more corners |
   | right click, or `n` | close the current lane and start the next one (lanes are numbered 1, 2, ... in the window) |
   | `u` | undo the last corner; with no open lane, reopen the last lane |
   | `s`, then 2 clicks | stop line: left end, then right end |
   | `h`, then 4 clicks | measuring points (optional): 4 road points whose ground positions you know, e.g. lane-marking corners |
   | `Enter` or `w` | save and quit; an open lane with 3 or more corners is closed first |
   | `Esc` or `q` | quit without saving |

   Draw each lane from the stop line back along the queue. A vehicle belongs to a lane when the bottom centre of its box is inside, so include the whole width of the lane.
4. **Answer in the terminal**, per lane in window order:
   - `approach`: the side of the intersection the traffic comes from, 8-point compass: `north`, `north_east_2`, `east`, `south_east`, `south`, `south_west`, `west`, `north_west`. A second arm on the same side gets `_2` (`north_east`). `TBD` if unsure.
   - `lane id`: Enter takes the proposal `{approach}_{n}`, with n = 1 at the kerb. Type another id to match `lane_map.json` (e.g. `north_east_1`).
     The proposal counts lanes in drawing order, so draw the kerb lane of each approach first. The tool says which lane is the kerb lane (`-> south_west_1 is the kerb lane of south_west`), warns with `!` if an id is not in `lane_map.json`, and ends with a lane list plus any warnings. `roi-render` labels the kerb lane `(kerb)`.
   - `direction`: `straight`, `left`, `right`, `straight_left`, `straight_right` or `TBD`.
   - `description`: free text, e.g. "Gazi Bulvari towards the station".
   - With measuring points: each point's ground position in metres as `x y` (any origin, e.g. `0 0`, `3.5 0`, `3.5 20`, `0 20`).
5. **Check it:** draw the saved lanes over the picture to a PNG and open it:

   ```bash
   .venv/bin/python -m corridor_edge roi-render tekel-meydani --image <snapshot.jpg>   # writes <snapshot>_roi.png
   open <snapshot>_roi.png
   ```

   To fix something, run `roi-tool` again; it overwrites `configs/roi/tekel-meydani.yaml`. The YAML holds only coordinates and may be committed; the pictures stay local.

### Configuration and telemetry

- `configs/live.yaml` holds every setting. Any key can be overridden from the environment: `EDGE_LIVE__<SECTION>__<KEY>`, e.g. `EDGE_LIVE__MODEL__DEVICE=mps`.
- Messages are DRAFT v0.2 `camera_observation` and `camera_health` ([shared/contracts](../shared/contracts/schemas/v0.2/), see [contracts/](contracts/README.md)), with `source: live_izum` (`synthetic` and envelope `synthetic: true` for the stub detector, the fake server or `synthetic: true` in `live.yaml`). They go to `data/raw/edge_telemetry/<date>.jsonl` (gitignored) and (default `sinks.mqtt: true`) to `izmir/corridor/v1/edge/cameras/{camera_id}/observation` and `.../health`. Nothing is ever sent to `edge/{intersection_id}/queue`.
- `ambulance` and `fire_truck` are always `null` (unknown) with the COCO weights, never 0. COCO `truck` counts as `light_commercial` (ASSUMPTION).
- Broker settings come from `EDGE_MQTT_*` (see `.env.example`). A local broker for testing, bound to this machine only:

```bash
printf 'listener 1883 127.0.0.1\nallow_anonymous true\n' > /tmp/mosquitto.conf
mosquitto -c /tmp/mosquitto.conf            # or: docker run -p 127.0.0.1:1883:1883 -v /tmp/mosquitto.conf:/mosquitto/config/mosquitto.conf eclipse-mosquitto
mosquitto_sub -h 127.0.0.1 -t 'izmir/corridor/v1/edge/cameras/#' -v
EDGE_MQTT_PORT=1883 .venv/bin/python -m corridor_edge run --live
```

If the broker is away, the run goes on: observations are dropped and counted, JSONL keeps working, and the client reconnects by itself.

**Against the project broker** (the Docker Compose stack, with its ACL): publish with the account `edge`. In the repo's `.env`, set `EDGE_MQTT_USERNAME=edge` and `EDGE_MQTT_PASSWORD` to the value of `MQTT_EDGE_PASSWORD`, then from `edge/`:

```bash
export $(grep -E '^EDGE_MQTT_' ../.env | xargs)     # only the EDGE_MQTT_* lines
.venv/bin/python -m corridor_edge run --live --minutes 10   # contacts IZUM: ask Demir first
```

With `--budget-id NAME` (used by `make demo-live-camera`) the run takes the recorder's limits:
only the first stream, one connection, weekdays 09:00–17:00 Istanbul, at most `--max-session-min`
(45) per session and `--budget-min` (120) in total for that budget id, charged to the ledger
even when the run fails. Outside the window or with a spent budget it refuses before connecting.

The backend shows the camera on the dashboard ("Live cameras", observability only) and at `GET /api/v1/cameras/{camera_id}`. Step by step, with PowerShell and the checks: [docs/runbook.md](../docs/runbook.md#live-cameras-observability-only). The backend rejects messages with another `schema_version` than `0.2.0` (older `0.1.0-draft` builds), a topic id that differs from `camera_id`, or a `source` that disagrees with the envelope's `synthetic`; `/api/v1/metrics` → `cameras.rejected_by_reason` counts them.

### Camera fleet

Every usable IZUM camera, without overloading the municipal server ([ADR 0007](../docs/decisions/0007-camera-fleet.md)). Settings: `fleet:` in `configs/live.yaml`; plan: `configs/fleet_plan.yaml`.

- **One connection budget** for everything: `gate.max_connections` (**2** since the ramp test of 2026-12-16, [report](reports/probe/ramp_2026-12-16.md): levels 1–3 clean, recommended 2). Above 1 only after a ramp test (`probe ramp`) recommended it, never above 3. The fleet refuses anything else. Single-camera commands (`run`, `record`) still open one connection.
- **Stream** cameras (`fleet.persistent_ids`, only `tekel-meydani`) keep a connection; with budget 1 they hold the slot 120 s and then yield it 120 s (with budget 2 the stream keeps its slot and one snapshot worker uses the other). **Snapshot** cameras get a visit: connect, 3 pictures within 3 s, disconnect. No camera more often than every 60 s.
- **Order:** stride scheduling, tier 1 (pilot and pilot-candidate cameras) weight 3, tier 2 (within 400 m of a signalised junction) 2, tier 3 1. Probe evidence decides the mode: a working camera is a snapshot camera, `channel_disabled` is disabled and asked again once a day, the rest are on probation (asked once a day until they answer).
- **Guards:** the drop rule of the probe and the live run, plus: a snapshot camera's failure is checked against the reference camera at once; if the reference works, it is the camera's own failure (6 of them in 5 minutes stop everything). After a counted drop all workers pause. HTTP 403/429 as before. Kill switch: `fleet-kill`, `kill -USR1 <pid>` or the file `data/raw/edge_telemetry/KILL`.
- **Detection:** one batched detector for all cameras, bounded queue, pictures older than `model.max_frame_age_s` dropped. Cameras without lanes publish whole-picture counts and `lanes: []`; `stopped` is `null` when it cannot be estimated (one picture), never 0. Messages carry `sampling` (mode, expected interval).
- **Preview** (`--preview`, 127.0.0.1 only): paged grid of downscaled annotated pictures with health, mode, refresh age and vehicles; filters `?state=`, `?mode=`, `?roi=`, `?q=`; `/camera/<id>` detail with the full picture, lanes and timing; a status bar with budget in use, queue, intervals, drop guard and kill switch; `/fleet` as JSON.
- **Live use:** only with Demir's go, between 09:00 and 17:00 Istanbul time, 15 minutes at most per run. Commands, ramp test and kill switch: [runbook](../docs/runbook.md#camera-fleet-live-observability-only).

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

### For Nihat (handoff)

*Written by Demir, 2026-12-12.* Read [docs/live_vision.md](docs/live_vision.md) and [ADR 0001](docs/decisions/0001-virtual-edge-from-izum-streams.md) first.

**Done and tested (offline, plus one short live check):**

- Camera registry from your workbook (`import-cameras`), with manual decisions in `configs/camera_review.yaml`.
- Gentle probe of the streams, and live ingestion: one connection, health states, backoff, stop on server drops, 60 s wait after a drop, drop log.
- YOLOv8n on CPU, MPS or CUDA (`model.device`), with COCO classes mapped in `configs/class_map.yaml`.
- Lane areas (`roi-tool`, `roi-render`), lane counts, stopped vehicles and queue length (approximate).
- DRAFT v0.2 `camera_observation` and `camera_health` messages ([shared/contracts](../shared/contracts/schemas/v0.2/)) to JSONL and MQTT; the broker ACL allows them (pending Ario's review).
- Preview on 127.0.0.1:8090, frame recorder, offline soak test.
- Live so far: TEKEL MEYDANI at night for 2.8 minutes (YOLOv8n on MPS: p50 19 ms, p95 64 ms). Lanes: none drawn yet; Demir draws `tekel-meydani` from a daytime snapshot.

**How to run it:** [Setup](#setup), then the [Commands](#commands) table. Without `--live` nothing contacts the municipal server; ask Demir before any live run, and keep to the limits in `live_vision.md`.

**Yours to continue:**

1. **ambulance and fire_truck.** COCO cannot see them: they are `null` in every message. Collect pictures with `record` (once the stream licence is clear), label them, fine-tune YOLOv8n, then add the classes to `configs/class_map.yaml` (they become counted, not `null`) and point `model.weights` at the new file. Implement `PlateFaceBlur` in `src/corridor_edge/record/recorder.py` before sharing any picture.
2. **TensorRT export.** `yolo export model=<weights> format=engine half=True` on the Jetson itself (engines are tied to the GPU and TensorRT version). `YoloDetector` passes the file to Ultralytics, which can load `.engine` files (untested here); set `model.device: cuda`. Check that p95 stays under 1/`rates.stream_hz`.
3. **Jetson deployment.** Use `opencv-python` (or the JetPack OpenCV), never with `opencv-python-headless` next to it; Torch from NVIDIA's JetPack wheels; `model.threads` small. Run `scripts/soak_offline.py --minutes 60 --yolo` there before any live use.
4. **ROI for the other cameras.** Daytime picture, `roi-tool`, `roi-render`, commit `configs/roi/<camera_id>.yaml`. Use the lane ids of `shared/contracts/registry/lane_map.json` where the camera's intersection has them. Only cameras with `view_verified: true` in `configs/camera_review.yaml` should get lanes.
5. **v0.2 `queue_telemetry`.** Not produced yet. Once a camera has lanes and a confirmed approach, map its lanes to `edge/{intersection_id}/queue` (needs Demir's approval; see the decision in `contracts/README.md`).

## Licensing

**Ultralytics YOLOv8 is AGPL-3.0; this repository is MIT.** That is fine for an open academic project. Ultralytics stays an **optional** extra of `edge/` (`.[yolo]`): never vendor or bundle its code or weights here. A commercial product would need an Ultralytics enterprise licence or an Apache-licensed detector; see [ADR 0001](docs/decisions/0001-virtual-edge-from-izum-streams.md).

## Interfaces

- **Produces:** [`queue_telemetry`](../shared/contracts/schemas/queue_telemetry.schema.json) on MQTT `izmir/corridor/v1/edge/{intersection_id}/queue` (DRAFT; not yet from the live cameras). The live cameras produce the DRAFT v0.2 `camera_observation` / `camera_health` messages ([shared/contracts](../shared/contracts/schemas/v0.2/)); the backend shows them as observability only.
- **Open questions:** see [`docs/interfaces.md`](../docs/interfaces.md#open-questions-by-owner) (questions 4, 6 and 7), and where inference runs (edge vs. central; see [`docs/architecture/`](../docs/architecture/README.md#open-questions-on-the-architecture)).

## Setup, run, test

See [Live vision](#live-vision-corridor_edge) for the package and above for the prototype.
