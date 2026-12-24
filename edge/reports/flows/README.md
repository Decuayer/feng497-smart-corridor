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

## Morning peak, 2026-12-24

A second recording, 09:00–09:44 (44.0 min, 11 pictures/s, 94 % of the time observed). Checked by hand on 422 s
(09:19:51–09:26:53). The model and settings are those of the table above; nothing was tuned on this window.

| Offline model | By hand | Automatic | Precision | Recall (95 % CI) | Total | Total, net |
|---|---|---|---|---|---|---|
| All lines | 111 | 128 | 0.80 | **0.92** (0.85–0.96) | +15 % | −4 % |
| Talatpaşa, kerb lane | 28 | 35 | 0.77 | 0.96 | +25 % | +21 % |
| Talatpaşa, median lane | 33 | 25 | 1.00 | 0.76 | −24 % | −24 % |
| Ziya Gökalp link | 50 | 68 | 0.74 | 1.00 | +36 % | −4 % |

- **In the peak the count is too high, not too low.** Cars that wait on a count line are counted again when their
  box moves back and forth. The same movement gives crossings against the one-way lane (20 on the link).
- "Net" takes those off (inbound − outbound). It helps here, but not at midday, when no queue stands on the line
  (test window −19 % → −25 %). So it is an option for sessions with a queue (`corridor_twin camera --net-counts`),
  not the default.
- By hand: 948 vehicles per hour in this window of the peak against 793 at midday on 18 December (119 in 540 s),
  **+20 %**. Two short windows on two days: an indication, not a profile.

## Five more cameras, 2026-12-24

Ten minutes each between 10:00 and 11:05, offline model, same settings. One count line per carriageway
(`configs/roi/`), drawn on daytime pictures. One line of each camera was checked by hand on about a minute, two lines
at Mürselpaşa; Yeşildere has a gap in the picture there and was not checked.

| Camera, line | Seconds | By hand | Automatic | Precision | Recall | Total |
|---|---|---|---|---|---|---|
| Altınyol, towards the camera | 51 | 62 | 66 | 0.94 | 1.00 | +6 % |
| Mürselpaşa, slip road | 59 | 7 | 8 | 0.88 | 1.00 | +14 % |
| Mürselpaşa, middle road | 59 | 47 | 47 | 0.98 | 0.98 | 0 % |
| Köstence bridge, away from the camera | 60 | 32 | 33 | 0.85 | 0.88 | +3 % |
| Cumhuriyet square, right arm | 60 | 19 | 23 | 0.70 | 0.84 | +21 % |
| **All** | | **167** | **177** | **0.90** | **0.95** (0.91–0.98) | **+6 %** |

- One minute per line is a plausibility check, not an accuracy measurement. The other seven lines are unchecked.
- **Tepecik is not counted.** Its slow vehicles hide each other: 255 of 839 crossings towards the camera go against the lane.
- These cameras have no stop line in view, so they give flows and no queue lengths.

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
  window: `hand_tekel_midday.csv`, `hand_tekel_midday_test.csv`, `hand_tekel_peak.csv` and `hand_new_cameras.csv` list every vehicle with its time.
- The main check is one camera, a midday and a morning peak, 16 minutes, 230 vehicles. Dusk and rain are not covered.
- The test window has 240 s, not 300 s: the recording ends there. It includes two stream gaps.

Files: `accuracy_test.json`, `accuracy_tuning.json`, `accuracy_peak.json`, `accuracy_new_cameras.json` (offline model), `*_live_model.json` (live model).
