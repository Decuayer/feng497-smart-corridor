# Lane areas (ROI)

One file per camera, `<camera_id>.yaml`, written by
`python -m corridor_edge roi-tool <camera_id> --image <picture> --drawn-on "<which picture>"`.

- Draw on a **daytime** picture. The round-1 thumbnails of 2026-12-11 were taken after sunset: do not use them.
- `approach` is a compass side (`south_west`, `_2` for a second arm), `id` is `{approach}_{n}` with n = 1 at the kerb, as in `shared/contracts/registry/lane_map.json`; `direction` is `TBD` until known. roi-tool marks the kerb lane and warns about ids that are not in the lane map.
- Without `homography` (4 points with known ground positions) **and** `stop_line`, the queue is `stopped vehicles x 7.5 m` (ASSUMPTION).

## tekel-meydani (Alsancak Station, camera looks south-west)

Drawn by Demir on the daytime snapshot of 2026-12-12 15:31.

| Lane | id / approach | Road | lane_map.json |
|---|---|---|---|
| 1 (yellow) | `south_west_1` / `south_west` | Şair Eşref Blv inbound, kerb lane | `732268594#11_0` (Şair Eşref Bulvarı) |
| 2 (blue) | `south_west_2` / `south_west` | Şair Eşref Blv inbound, median lane | `732268594#11_1` |
| 3 (green) | `TBD` / `south_west_2` | Ziya Gökalp Blv inbound, across the median | **none: for Öykü** |

- **For Öykü:** no edge named Ziya Gökalp Bulvarı enters `alsancak_station` (`cluster_1080419133_1080419144`) in `ai/sim_fixtures/osm_alsancak_v1`. Its edges there are 1-lane residential ones ending 117 m or more away. The edges that do enter are Şair Eşref (`732268594#11`, mapped `south_west`), Talatpaşa (`1359944727#0`, mapped `west`; arriving from about 247°, so not Ziya Gökalp), Talatpaşa (`1304275014`, `north_east_2`) and a link (`634192220`, `north_east`). Lane 3 therefore stays `TBD` on a second south-west arm until the network has that road, or until it is decided that the camera sees it but the model does not need it.
- Stop line along the bottom edge of lanes 1 and 2.
- The files contain only coordinates, no picture: they may be committed.
