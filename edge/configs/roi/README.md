# Lane areas (ROI)

One file per camera, `<camera_id>.yaml`, written by
`python -m corridor_edge roi-tool <camera_id> --image <picture> --drawn-on "<which picture>"`.

- Draw on a **daytime** picture. The round-1 thumbnails of 2026-12-11 were taken after sunset: do not use them.
- `approach` is a compass side (`south_west`, `_2` for a second arm), `id` is `{approach}_{n}` with n = 1 at the kerb, as in `shared/contracts/registry/lane_map.json`; `direction` is `TBD` until known. roi-tool marks the kerb lane and warns about ids that are not in the lane map.
- Without `homography` (4 points with known ground positions) **and** `stop_line`, the queue is `stopped vehicles x 7.5 m` (ASSUMPTION).

## tekel-meydani (Alsancak Station, camera looks north-east)

Drawn by Demir on the daytime snapshot of 2026-12-12 15:31. Lane ids and approaches corrected the same day with the SUMO network: see `scripts/render_junction.py`.

| Lane | id / approach | Road | lane_map.json, SUMO connections |
|---|---|---|---|
| 1 (yellow) | `north_east_2_1` / `north_east_2` | Talatpaşa Blv inbound, kerb lane | `1304275014_0` (Talatpaşa Bulvarı): straight to Şair Eşref |
| 2 (blue) | `north_east_2_2` / `north_east_2` | Talatpaşa Blv inbound, median lane | `1304275014_1`: straight to Şair Eşref, left to Ziya Gökalp |
| 3 (green) | `north_east_1` / `north_east`, direction `left` | Link to Ziya Gökalp Blv, across the island | `634192220_0` (no OSM name, `highway.primary_link`, 1 lane, 32 m): only `L` to `566316435#0` Ziya Gökalp Bulvarı |

- **Correction:** this file and `docs/live_vision.md` said at first that no Ziya Gökalp edge enters `alsancak_station` and that the camera looks south-west. Both were wrong. The Ziya Gökalp traffic enters on the unnamed link `634192220`; only the edge it leaves on (`566316435#0`) carries the name. All three camera lanes come from the north-east, toward the camera, which stands about 12 m west-north-west of the junction centre (registry coordinates) and looks about 35° (ASSUMPTION: estimated from the picture). The kerb is on the left of the picture because the traffic drives toward the camera.
- Lanes 1–2 keep direction `TBD`. SUMO gives lane 1 straight only and lane 2 straight or left, but the road markings have not been checked in the picture.
- Stop line along the bottom edge of lanes 1 and 2.
