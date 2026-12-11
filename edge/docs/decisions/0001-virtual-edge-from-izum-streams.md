# Edge ADR 0001: A virtual edge on the public IZUM camera streams

- **Status:** Proposed (in use; to be reviewed by Nihat and the team)
- **Date:** 2026-12-11
- **Deciders:** Demir Cücü

## Context

Our own edge cameras and Jetson boards are not available. The municipality (İzBB) publishes MJPEG streams of its traffic cameras, but the stream licence is unconfirmed and the server drops streams when it gets several connections, and sometimes with one.

## Decision

1. `corridor_edge` reads the IZUM streams on a normal computer as a "virtual edge": one persistent stream (`tekel-meydani`, Alsancak Station), 2 pictures per second to YOLOv8n, other cameras off.
2. It stops all connections after two server-side drops within 5 minutes, waits at least 60 s after any drop, and stays within the limits in [live_vision.md](../live_vision.md) until İzBB answers.
3. Its messages are edge-only DRAFT schemas (`camera_observation`, `camera_health`, `source: live_izum`) on `edge/cameras/...`, never `edge/{intersection_id}/queue`.
4. Detection uses Ultralytics YOLOv8n as an **optional** dependency (`pip install -e ".[yolo]"`).

## Licence of the detector

- Ultralytics (code and the YOLOv8 weights) is **AGPL-3.0**; this repository is **MIT**.
- That is fine for an open academic project: we do not vendor or bundle Ultralytics code or weights, the extra stays optional, and the source of everything we run is public.
- A **commercial product**, or a closed service built on this code, would need an Ultralytics enterprise licence or a detector under a permissive licence (for example an Apache-2.0 model such as RT-DETR from its original authors, or YOLOX). The `Detector` interface in `src/corridor_edge/detect/detector.py` keeps that swap small.

## Alternatives considered

- **Wait for our own hardware:** no data from real streets until late in the project.
- **Only SUMO:** no check of the vision stack on real pictures.
- **Many cameras in turn:** tried on 2026-12-11; the server dropped every stream about 5 times in 6 minutes.

## Consequences

- Live data cover one approach area of one pilot intersection; the other five come from SUMO.
- Detection quality, real rates and server behaviour must be measured; the night check of 2026-12-11 is only a first look.
- If İzBB says no, the package still runs on our own cameras: only the stream URLs change.
