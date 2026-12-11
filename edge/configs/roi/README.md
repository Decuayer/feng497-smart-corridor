# Lane areas (ROI)

One file per camera, `<camera_id>.yaml`, written by
`python -m corridor_edge roi-tool <camera_id> --image <picture> --drawn-on "<which picture>"`.

- Draw on a **daytime** picture. The round-1 thumbnails of 2026-12-11 were taken after sunset: do not use them.
- `approach` and `direction` are free text; Öykü maps them to SUMO lane ids later. `TBD` until known.
- Without `homography` (4 points with known ground positions) and `stop_line`, the queue is `stopped vehicles x 7.5 m` (ASSUMPTION).
- The files contain only coordinates, no picture: they may be committed.
