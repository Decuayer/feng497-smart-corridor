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

## Live mode (decided 2026-12-11)

- **After any server-side drop, wait at least 60 s plus up to 30 s** before connecting again, so a quick retry never looks like a second drop. Every drop goes to `data/raw/edge_telemetry/drops.jsonl` (time, stream age, pictures, wait) to show whether the server resets streams on a schedule.

- **One persistent stream on `tekel-meydani`**, Alsancak Station's own camera. It sends about 12 pictures per second; 2 per second are analysed.
- **No round robin.** All other cameras are off. If selected, each takes at most one snapshot per 15 minutes, and they need a second connection, which is not allowed by default.
- **When everything stops:** server-type failures (stream cut, instant empty reply, no answer, HTTP 5xx) on 2 different cameras, or twice on the persistent stream, within 5 minutes. Only a person restarts it.
- **One camera failing** only marks that camera: "Channel is disabled", or no answer twice in a row, puts it on the local disabled list for a day. The probe then checks `tekel-meydani` right away, to tell a broken camera from a broken server.
- So live data cover one approach area of one pilot intersection. The other five need the simulation or other sources.

## Lanes and queues (approximate)

- Lanes are polygons drawn with `roi-tool` on a **daytime** picture; a vehicle belongs to the lane that contains the bottom centre of its box.
- **Stopped** = a box of the same class overlapped it (IoU 0.6) in the previous analysed picture, at most 3 s earlier. At 2 pictures per second this is not tracking: slow traffic can look stopped, and hidden vehicles are missed.
- **queue_m** = with a homography and a stop line, the ground distance from the stop line to the farthest stopped vehicle; otherwise stopped vehicles x 7.5 m (ASSUMPTION).
- No camera has lanes yet. `tekel-meydani` gets them from the daytime snapshot; its approach stays TBD until then.
