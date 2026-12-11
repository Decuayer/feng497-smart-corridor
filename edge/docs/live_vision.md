# Live vision: design and findings

Work in progress. Ingestion is tested **only offline**, against a fake camera server.

```mermaid
flowchart LR
  IZUM["IZUM MJPEG"] --> GATE["ServerGate<br/>1 connection, 5 s pause"]
  GATE --> READ["Reader + frozen detector"]
  READ --> HEALTH["Health machine<br/>backoff, circuit breaker"]
  READ --> SLOT["Latest-frame slot<br/>one per camera"]
  SLOT -.-> NEXT["YOLO, ROI, telemetry<br/>(next milestones)"]
```

## Findings

- **"Frozen" cameras were mostly disabled or unresponsive.** Of the 24 cameras that Nihat saw as frozen, the round of 2026-12-11 found 2 live, 2 disabled by the server, 16 without a reply and 4 unclear. None showed a still picture.
- **The freeze thresholds are therefore uncalibrated** (`window_s: 15`, `eps: 0.5`). The detector stays. Quiet night scenes could be reported as frozen by mistake.
- **The pilot intersections are poorly covered.** Only Alsancak Station has a working camera within 60 m (TEKEL MEYDANI). Live cameras cannot be the only state source for the six MARL agents. They can validate the vision stack, help to calibrate SUMO demand, and feed a demo. All mappings still need a manual check.
- **The server does not tolerate our parallel connections well**, see [the summary for IzBB](../reports/probe/izbb_summary_2026-12-11.md).

## Consequences of one connection

- Only one camera can stay connected (`stream_ids`), and only if it is the only one selected.
- Otherwise the cameras take turns with single snapshots. ESTIMATE: about 8 s per camera (connect, preview, picture, 5 s pause), so about 100 s between two pictures of one camera with the 13 default streams. The wanted 2 Hz and 0.2 Hz are not reachable, and queues cannot be followed over time.
- Two server-side drops within 5 minutes (ASSUMPTION for "a short window") stop all live connections until somebody starts the program again.
