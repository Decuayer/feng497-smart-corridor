# Counting accuracy at tekel-meydani

2026-12-20. Recording: 2026-12-18, 12:00 local time, 10.9 min, 5.9 pictures/s, hazy daylight, one
camera, three count lines. Pictures stay local; this folder holds numbers only.

## Result

| Window | Model | By hand | Automatic | Precision | Recall (95 % CI) | Total |
|---|---|---|---|---|---|---|
| Tuning, 300 s | live: YOLOv8n, 640 px | 71 | 45 | 0.89 | 0.56 (0.45–0.67) | −37 % |
| Tuning, 300 s | offline: YOLOv8m, 960 px | 71 | 73 | 0.82 | 0.85 (0.74–0.91) | +3 % |
| **Test, 240 s** | live: YOLOv8n, 640 px | 48 | 26 | 0.85 | **0.46** (0.33–0.60) | −46 % |
| **Test, 240 s** | offline: YOLOv8m, 960 px | 48 | 39 | 0.87 | **0.71** (0.57–0.82) | −19 % |

- **The live edge count finds about half of the vehicles.** Use it as an indication, not as a flow.
- **Offline counts now use the larger model** (`offline_model` in `configs/live.yaml`). On pictures it was
  not chosen on, it still misses about three of ten vehicles.
- Motorcycles are the weakest class: the live model found none of 17, the offline model 9 of 17.
- Per line the offline model errs both ways (test window: −22 % kerb lane, −42 % median lane, 0 % link;
  tuning window: +38 % on the link, where waiting cars jitter on the line). Do not read single lanes.
- The cause is the detector, not the tracker: around most missed vehicles there is no box at all.

## Method

1. Slit-scan sheets (the pixels on each count line, picture by picture) show every object that passes.
   Unclear and all link events were checked on the pictures. Pedestrians and one bicycle are left out.
2. Both hand lists were finished before they were compared with an automatic count. The totals of the
   live model for the whole session had been seen before the first list.
3. Five model and size combinations with three tracker settings were compared on 60–360 s only. The best
   one was then run once on 360–600 s.
4. [`../../scripts/count_accuracy.py`](../../scripts/count_accuracy.py): one-to-one matching per line within ±1 s of
   the interval in which the vehicle is on the line; Wilson intervals.

## Limits

- **The hand count was made by Claude (AI assistant), not by a person.** A team member should recount one
  window: `hand_tekel_midday.csv` and `hand_tekel_midday_test.csv` list every vehicle with its time.
- One camera, one midday, 9 minutes, 119 vehicles. Peak queues, dusk and rain are not covered.
- The test window has 240 s, not 300 s: the recording ends there. It includes two stream gaps.

Files: `accuracy_test.json`, `accuracy_tuning.json` (offline model), `*_live_model.json` (live model).
