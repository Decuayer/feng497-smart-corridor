# Handoff notes, 2026-12-12 (branch feat/edge-live-ingest)

Written for Öykü, Nihat and Ario by Demir's session. The details are in `edge/README.md` (section "For Nihat (handoff)"), `edge/docs/live_vision.md` and `edge/docs/pr_checklist.md`.

## Öykü: camera lanes at alsancak_station and SUMO

Camera `tekel-meydani` stands about 12 m west-north-west of the junction centre and looks about north-east. The heading (35°) is estimated from the picture: ASSUMPTION. It sees the three incoming lanes from the north-east, and no other arm. Lanes are in `edge/configs/roi/tekel-meydani.yaml`. The checking pictures are local only (`data/raw/edge_review/`). Re-draw the network picture with:

    cd edge && .venv/bin/python scripts/render_junction.py alsancak_station tekel-meydani --heading 35 --out ../data/raw/edge_review/alsancak_station_sumo.png

| Camera lane | lane_map.json id | SUMO lane | Edge | SUMO connections |
|---|---|---|---|---|
| 1 (yellow, kerb) | `north_east_2_1` | `1304275014_0` | Talatpaşa Bulvarı, 2 lanes, 33 m | straight to Şair Eşref (`510687711#0`) |
| 2 (blue, median) | `north_east_2_2` | `1304275014_1` | same | straight to Şair Eşref; left to Ziya Gökalp (`566316435#0`) |
| 3 (green) | `north_east_1` | `634192220_0` | no name, `highway.primary_link`, 1 lane, 32 m | only `L` (partial left) to Ziya Gökalp (`566316435#0`) |

Mismatches and questions:

1. **The Ziya Gökalp link has no name.** In the network only the outgoing edge `566316435#0` is called Ziya Gökalp Bulvarı. The incoming link `634192220` is unnamed, and that is why my first search missed it.
2. **Lane counts match** what the camera shows: 2 lanes on Talatpaşa, 1 on the link.
3. **The approach names are surprising.** lane_map.json calls the 1-lane link the first arm (`north_east`) and the 2-lane Talatpaşa the second arm (`north_east_2`). This is consistent and the camera uses it, but you may want to swap the names before more cameras rely on them.
4. **Two ways into Ziya Gökalp.** In SUMO, Talatpaşa lane `1304275014_1` may also turn left into Ziya Gökalp, next to the link. Whether the real median lane allows that is not visible in the 800×480 picture; the road markings would tell. Camera lanes 1–2 keep direction `TBD` until then. Lane 3 is `left`.
5. Approaches `south_west` (Şair Eşref) and `west` (Talatpaşa from the west) are not seen by any camera.

## Nihat: the edge pipeline

**Built (all offline-tested; one live camera):** camera registry and probe, ingestion of one persistent stream with a server guard, YOLOv8n telemetry (DRAFT `camera_observation` and `camera_health` messages over MQTT plus JSONL), ROI lanes with counts and stopped vehicles, `roi-tool` and `roi-render`, a local preview on 127.0.0.1:8090, a frame recorder and an offline soak test. How to run it: the command table in `edge/README.md`.

**Server behaviour:** the IZUM server closes a healthy stream after 2 to 3 minutes. The supervisor treats that as a session rotation: it reconnects after 10–15 s, and the close counts toward the stop rule only if the reconnect fails. After real failures it waits 60–90 s.

**Detection gaps seen on 2026-12-12 (daylight, YOLOv8n, 640 px):**

- **Motorcycles and scooters are missed.** At least 3 of the 10 sample pictures show one with no box; the whole 6.6-minute run found 1 motorcycle.
- **Yellow taxis come out as `light_commercial`** (3 of 10 samples). The COCO `truck` class is mapped to light_commercial, so that count is inflated. A small white van was labelled `car`.
- **Parked or queued?** Standing vehicles are found, and "stopped" (IoU ≥ 0.6 with the previous picture, ≤ 3 s earlier) is right for them: the boxes moved a median 1–2 px/s. But a parked car and a queuing car look the same. A tracker or a longer time window would separate them.
- Distant and hidden cars are partly missed. Night pictures miss cars that show only headlights.
- 7 `bus` detections in the run are unconfirmed: no bus appears in the samples.

**Dataset:** `python -m corridor_edge record --live --every 30 --minutes N` saves pictures plus `metadata_<date>.jsonl` (time, camera, size, SHA-1) under `data/raw/izum_frames/` (gitignored: people and number plates). It is meant for the fine-tuning set. The blur hook (`--blur-plates-faces`) is an interface only. Live recording needs the licence answer from İzBB first.

**Yours to continue:** ambulance and fire_truck classes (fine-tuning; the schema already has the fields, sent as `null`), TensorRT export, Jetson deployment (run `scripts/soak_offline.py --yolo` there first), the blur implementation, a tracker, and ROI for other cameras (`roi-tool`, then `render_junction.py` to check the mapping).

## Ario: FYI, no review needed

- `backend/mqtt/acl.template`: the `edge` user may write, and `backend` may read, `izmir/corridor/v1/edge/cameras/+/observation` and `.../health`. It was tested against a local Mosquitto with the backend's own test helpers (8 of 8 checks).
- DRAFT schemas `edge/contracts/camera_observation.schema.json` and `camera_health.schema.json`, plus two DRAFT rows in `shared/contracts/mqtt_topics.md`.
- Both were approved by Demir as project manager. Nothing in the backend reads these topics yet.
