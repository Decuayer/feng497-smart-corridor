# Flow counting: how many vehicles pass

*Added 2026-12-18 (presentation task, authorised by Demir in Nihat's module).* Until now the
camera pipeline counted vehicles **present** in each picture (about 2 per second) and estimated
"stopped" vehicles by box overlap. It could not say how many vehicles **pass** an approach, which
is what a traffic model needs (veh/h). This adds tracking and virtual count lines for
persistent-stream cameras (today only `tekel-meydani`).

## Pipeline

```mermaid
flowchart LR
  REC["record-flows --live<br/>1 connection, 8 pictures/s"] --> FR["frames/*.jpg + index.jsonl<br/>(local, gitignored)"]
  FR --> DET["detector (YOLOv8n, any backend)<br/>cached in detections.jsonl"]
  DET --> TR["Tracker (ByteTrack-style)"]
  TR --> CL["Count lines per lane<br/>inbound / outbound"]
  CL --> BINS["1-min and 5-min bins<br/>veh/h per lane and class, queue"]
  BINS --> OUT["flows_1min.jsonl, flows_5min.jsonl,<br/>crossings.csv, flows_summary.json"]
```

- **Recording** (`corridor_edge record-flows`, `flow/recorder.py`): one persistent stream, every
  analysed picture saved at 6–10 Hz (default 8) with an index (`seq`, time, connection number).
  Counting runs offline on exactly these pictures, so the automatic count and the hand count
  (ground truth) see the same thing, and tracking can be tuned and re-run without the camera.
- **Tracking** (`flow/tracker.py`): a small ByteTrack-style tracker in numpy (constant-velocity
  prediction, IoU matching of high-confidence boxes first, then low-confidence boxes for the
  unmatched tracks, a near-miss gate for fast vehicles close to the camera, majority-vote class).
  **Decision (ASSUMPTION):** not Ultralytics' `model.track()`, because that ties tracking to one
  backend and to the AGPL package; this tracker works with every runtime of Phase 2b (PyTorch,
  ONNX Runtime, CoreML, TensorRT) and is testable without weights.
- **Count lines** (`flow/counter.py`, `count_lines` in `configs/roi/<camera>.yaml`): a segment
  per lane with an `inbound` side. A vehicle counts **once** when its track's anchor (bottom
  centre of the box) moves across the segment. Crossings against the inbound side are counted
  separately as `outbound` (a check of the direction). A crossing of an unconfirmed track
  (< 3 matches) waits and is counted with its own time once the track is confirmed; it is
  dropped if the track ends first.
- **Session rotations** (the server closes a healthy stream after 2–3 min): every reconnect is a
  gap. The tracker resets, nothing is counted across the gap, and the gap's time is **not**
  observed time: flows are `count / observed seconds × 3600`. A vehicle that crosses during the
  gap is missed (under-count, reported as coverage), never counted twice.
- **Bins** (`flow/bins.py`): per lane and class, inbound/outbound counts, flow veh/h, mean
  vehicles present, mean/max stopped (confirmed tracks slower than 12 px/s) and queue
  (stopped × 7.5 m, no homography: ASSUMPTION). A bin observed for less than half its length
  has `flow_veh_h: null`.

## tekel-meydani count lines

| Line | Lane | Where | Inbound |
|---|---|---|---|
| `tp_kerb` | `north_east_1` Talatpaşa Blv, kerb lane | y = 400 of the 800×480 picture, across the lane | down the picture (towards the camera) |
| `tp_median` | `north_east_2` Talatpaşa Blv, median lane | y = 400, across the lane | down the picture |
| `zg_link` | `north_east_2_1` Ziya Gökalp link | middle of the link, perpendicular to it | towards the lower right |

ASSUMPTION: the stop line drawn on 2026-12-12 lies on the bottom edge of the picture, where boxes
are cut off and tracks end; the Talatpaşa lines are therefore drawn parallel to it, 75 px
before it. The inbound sides follow the lane descriptions (all three lanes come from the
north-east towards the camera); the first recording checks them (`outbound` must stay small).
`roi-tool` writes a new file without `count_lines`: add them again after redrawing the lanes.

## Commands (in `edge/`)

| Command | What it does |
|---|---|
| `python -m corridor_edge record-flows --session morning --minutes 45` | Checks the limits and the configuration; contacts nothing |
| `... record-flows --live --session morning --minutes 45` | Records. Refuses outside weekdays 09:00–17:00 Istanbul time, above 45 min per session or above the 120-min budget in `data/raw/edge_telemetry/live_ledger.json`; one connection; stops at the first counted drop and on HTTP 403/429 |
| `python -m corridor_edge flows ../data/raw/tekel_flows/<session>` | Offline tracking and counting of a session |
| `... record-plan plan.yaml --detach` | Runs the planned sessions unattended (`flow/schedule.py`): waits for mains power inside the slot, repeats a run that ended without a guard, cancels everything after a guard, writes `data/raw/edge_telemetry/schedule/status.json`. Survives the end of the shell |
| `scripts/record_flows.sh` | The three weekday sessions (09:00–09:45, 12:00–12:30, 16:10–16:55), each followed by `flows` |
| `scripts/record_flows.sh --date 2026-12-21 --peaks` | Waits for that weekday, then records the two peak sessions only. Refuses on battery, checks the power again before each session and logs the `pmset` state |

## Unattended sessions (`record-plan`)

```yaml
slots:
- {name: tekel-morning, date: 2026-12-24, start: "09:00", end: "09:45",
   command: [record-flows, --live, --session, morning, --minutes, "{minutes}", --hz, "12"]}
```

`--dry-run` prints the plan. After a server guard or HTTP 403/429 the file `STOPPED` in the schedule
folder cancels every later slot until a person removes it. Run it from a frozen copy of `edge/`
when the working tree changes branches meanwhile.

## Accuracy

Hand-counted on the recording of 2026-12-18 ([`reports/flows/`](../reports/flows/)), on a window that was not
used for choosing the model: the **live** model finds 46 % of the vehicles, the larger **offline** model of
`flows` 71 %; 85–87 % of their counts are real. Camera counts are therefore too low. State this next to
every flow taken from them.

## Tests

`tests/test_flow.py` (offline): tracker identity at 8 Hz, low-confidence continuation, lost
tracks, class vote; crossing once per lane and direction, side-by-side vehicles, jitter on the
line, unconfirmed tracks, reconnect gaps, picture scaling; bins (veh/h, coverage, null);
live-window and budget rules; the recorder against the fake MJPEG server (index, reconnects,
stop at the first counted drop, stop on 403); the offline run with a fake detector and the
detection cache.
