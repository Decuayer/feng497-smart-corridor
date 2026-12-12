# Live vision: design and findings

Work in progress. Ingestion is tested **only offline**, against a fake camera server.

```mermaid
flowchart LR
  IZUM["IZUM MJPEG"] --> GATE["ServerGate<br/>1 connection"]
  GATE --> READ["Reader + frozen detector"]
  READ --> HEALTH["Health machine<br/>backoff, circuit breaker"]
  READ --> SLOT["Latest-frame slot<br/>one per camera"]
  SLOT --> LOOP["Inference loop<br/>newest picture, max age 2 s"]
  LOOP --> YOLO["YOLOv8n<br/>own thread, MPS/CUDA/CPU"]
  YOLO --> MSG["camera_observation<br/>(DRAFT, validated)"]
  HEALTH --> HMSG["camera_health"]
  MSG --> SINKS["JSONL + MQTT"]
  HMSG --> SINKS
  MSG --> PREV["Preview 127.0.0.1:8090<br/>mosaic, health"]
  SLOT --> REC["Recorder<br/>data/raw/izum_frames"]
  YOLO --> ROI["Lanes and queues<br/>configs/roi/"]
  ROI --> MSG
```

- One asyncio loop for the network. JPEG decoding runs in worker threads, inference in one dedicated thread, so Torch and MPS always stay on the same thread.
- No queues anywhere: each camera has one slot. A slow detector means pictures are overwritten (counted), never a growing delay.
- Telemetry is checked against its schema before it is sent. An invalid message is logged and dropped.

## Findings

- **"Frozen" cameras were mostly disabled or unresponsive.** Of the 24 cameras that Nihat saw as frozen, the round of 2026-12-11 found 2 live, 2 disabled by the server, 16 without a reply and 4 unclear. None showed a still picture.
- **The freeze thresholds are therefore uncalibrated** (`window_s: 15`, `eps: 0.5`). The detector stays. Quiet night scenes could be reported as frozen by mistake.
- **The pilot intersections are poorly covered.** Only Alsancak Station has a working camera within 60 m (TEKEL MEYDANI). Live cameras cannot be the only state source for the six MARL agents. They can validate the vision stack, help to calibrate SUMO demand, and feed a demo. All mappings still need a manual check.
- **The server does not tolerate our parallel connections well**, see [the summary for IzBB](../reports/probe/izbb_summary_2026-12-11.md).

## Live check, 2026-12-11 22:02 (Izmir time)

One stream on `tekel-meydani`, YOLOv8n on MPS, 2 Torch threads, machine load 18 to 22 (MARL training running).

- Stopped by the guard after 2.8 of 10 minutes: the server closed the stream at 22:05:17, and closed the reconnection 2 s later without a picture.
- 288 pictures analysed, 1.72 per second (target 2). Inference p50 19 ms, p95 64 ms.
- Detections: 309 car, 1 light_commercial, no bus or motorcycle; about 1 car per picture. Night and haze, light traffic: near cars are found, far cars with only headlights are missed.
- 297 MQTT messages reached the local broker (288 observations, 9 health); all messages were schema-valid.
- So even a single connection gets dropped. An 8-minute single stream at 20:06 was not.

## Daytime session, 2026-12-12 15:33 (Izmir time)

One stream on `tekel-meydani`, YOLOv8n on MPS, run by `scripts/daytime_session.sh` (log `reports/probe/raw/daytime_2026-12-12_1531.log`, summary `data/raw/edge_telemetry/run_20261212T123326Z.json`, both local).

- 551 pictures analysed in 6.6 min, 1.4 per second (the two reconnect waits included). Inference p50 17 ms, p95 25 ms.
- Detections: 5213 car, 191 light_commercial, 7 bus, 1 motorcycle; about 9.5 cars per picture.
- The server closed the stream twice (`drops.jsonl`):

| Close | Stream age | Pictures | Then |
|---|---|---|---|
| 15:35:40 | 134 s | 1408 | waited 76 s, the new connection worked at once |
| 15:39:59 | 183 s | 2169 | the guard stopped the run (2 failures within 10 min) |

- With the 2026-12-11 22:05 close (about 168 s), the server seems to end healthy stream sessions after **2 to 3 minutes**. ASSUMPTION: a session limit on the server, not trouble.
- **Session rotation** (since this session): a server close of a stream that ran at least 60 s (`reconnect.rotation_min_age_s`) and delivered pictures is logged with `"reason": "session_rotation", "counted": false`. A short wait of 10–15 s follows (`reconnect.after_rotation_s`, decided 2026-12-12), and the close does not count toward the stop rule. After real failures the wait stays 60–90 s. If the next connection fails in any way, that close is counted after all (at its own time), together with the new failure, so two real failures still stop everything. Real failures are connect errors, timeouts, no first picture, and any close within 60 s of connecting. The rule only names a close within 30 s; ASSUMPTION: closes between 30 and 60 s count too, to stay on the safe side. On 2026-12-11 the reconnection was closed after 2 s without a picture: under the new rule that still counts, and that run would still have stopped.
- With the 10–15 s wait after a rotation, about 8 % of the time goes to reconnecting (it would be a third with 60–90 s).

## Live mode (decided 2026-12-11)

- **After any server-side drop, wait at least 60 s plus up to 30 s** before connecting again, so a quick retry never looks like a second drop. Every drop goes to `data/raw/edge_telemetry/drops.jsonl` (time, stream age, pictures, wait) to show whether the server resets streams on a schedule.

- **One persistent stream on `tekel-meydani`**, Alsancak Station's own camera. It sends about 12 pictures per second; 2 per second are analysed.
- **No round robin.** All other cameras are off. If selected, each takes at most one snapshot per 15 minutes, and they need a second connection, which is not allowed by default.
- **When everything stops:** server-type failures (stream cut, instant empty reply, no answer, HTTP 5xx) on 2 different cameras, or twice on the persistent stream, within 5 minutes (the daytime script uses 10). A session rotation (see above) is not a failure unless the reconnect fails. Only a person restarts it.
- **One camera failing** only marks that camera: "Channel is disabled", or no answer twice in a row, puts it on the local disabled list for a day. The probe then checks `tekel-meydani` right away, to tell a broken camera from a broken server.
- So live data cover one approach area of one pilot intersection. The other five need the simulation or other sources.

## Lanes and queues (approximate)

- Lanes are polygons drawn with `roi-tool` on a **daytime** picture; a vehicle belongs to the lane that contains the bottom centre of its box.
- **Stopped** = a box of the same class overlapped it (IoU 0.6) in the previous analysed picture, at most 3 s earlier. At 2 pictures per second this is not tracking: slow traffic can look stopped, and hidden vehicles are missed.
- **queue_m** = with a homography and a stop line, the ground distance from the stop line to the farthest stopped vehicle; otherwise stopped vehicles x 7.5 m (ASSUMPTION).
- `tekel-meydani` has 3 lanes (see `configs/roi/README.md`), all coming from the north-east toward the camera: Talatpaşa Blv inbound (`north_east_2_1` kerb, `north_east_2_2` median) and the left-turn link to Ziya Gökalp Blv (`north_east_1`, SUMO edge `634192220`). Correction: an earlier version said the camera looks south-west and that Ziya Gökalp is not in the SUMO network; both were wrong. No homography yet, so queue_m is stopped x 7.5 m.

### First lane figures (replay of the 2026-12-12 daytime detections, 551 pictures, 0.53 s apart)

| Lane | Vehicles per picture (mean / max) | Pictures with a vehicle | "Stopped" (mean / max) |
|---|---|---|---|
| north_east_2_1 (Talatpaşa, kerb) | 0.65 / 4 | 42 % | 0.39 / 4 |
| north_east_2_2 (Talatpaşa, median) | 0.60 / 3 | 42 % | 0.42 / 2 |
| north_east_1 (link to Ziya Gökalp) | 3.37 / 8 | 93 % | 2.59 / 6 |
| outside the lanes | 5.21 / 12 | 96 % | |

- More than half of all detections are outside the lanes: the cross street at the top, parked cars along the far kerb, the far side of the junction. The camera-wide `counts_by_class` (about 9.5 cars per picture) includes all of them; only `lanes` is per approach.
- "Stopped" holds up: the bottom edge of the boxes marked stopped moved a median 1–2 px/s, and only 11 % (lane 1), 5 % (lane 2) and 1 % (lane 3) moved more than 20 px/s. These vehicles were standing, most likely queuing at the signal. Stopped and parked look the same: some of lane 3's standing vehicles may be parked. That needs a longer look (minutes) or a tracker (for Nihat).
- Computed offline from the boxes in the local telemetry (`data/raw/edge_telemetry/2026-12-12.jsonl`), with today's lanes.

## Offline soak, 2026-12-12 (fake server, stub detector)

`scripts/soak_offline.py --minutes 60`: 4 streams and 5 snapshot cameras on the fake server, which goes down for 10 s every 2 min; one stream closes after 5 pictures, one is frozen; lanes, JSONL, MQTT, preview and recorder all on; ends with SIGTERM.

| | Run 1 | Run 2 (after the fix) |
|---|---|---|
| Analysed pictures | 13 183 | 13 191 |
| Good cameras up | 79–80 % (the outages are 8 %, plus the reconnect wait) | 79–80 % |
| Telemetry | 16 053 JSONL + MQTT, 0 invalid, 0 dropped | 16 006, 0 invalid, 0 dropped |
| Preview / recorder / drops logged | 60 of 60 / 236 / 418 | 60 of 60 / 238 / 415 |
| Clean shutdown | 0 connections, no task left | same |
| Process memory (macOS footprint) start / 10 min / end / max | 66 / 79 / 96 / 97 MB | 66 / 78 / 95 / 109 MB |

- **Leak found and fixed** (`93b7df0`). tracemalloc showed the closed connections (httpx responses, anyio protocols, asyncio locks) were freed only by full garbage collections: the kept exception's traceback pointed back to the frame that held it. After the fix the Python heap after `gc.collect()` is flat: 14.4 MB at 10 min, 14.5 MB at 25 min (`--tracemalloc`).
- **Still open:** the process footprint still rises by about 17 MB in an hour and goes up and down (max 109, end 95). The Python heap does not explain it: it is native memory (OpenCV, the allocator) or how macOS counts it. The soak's memory check (end ≤ 10 min + 15 %) therefore still fails. Whether it levels off over longer runs is not known yet.
- **The 2-hour run never finished.** The laptop went to sleep with its lid closed (on battery) 46 min in, and macOS's monotonic clock (`mach_absolute_time`) stops during sleep, so after 10 hours the run had counted only about 108 awake minutes. It was still working (telemetry up to the stop) and was stopped by hand. Since then the soak, `run --minutes` and `record --minutes` measure their length by the wall clock. Shutting down may take 60 s at most, after which they dump their stacks and exit with code 1. The soak also writes `OUT/soak.log` with how long the machine slept, and starts `caffeinate -i` for runs of 30 minutes or more. That stops idle sleep, not closing the lid on battery.
