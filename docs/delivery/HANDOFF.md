# Handoff notes: final delivery

What changed in your module while you were not in the room, what to check, and what is still needed. All changes were
authorised by Demir Cücü. Contracts stay DRAFT until you approve them.

## Öykü: `simulation/`

- **`izmir_twin_v3`** (new): a larger network, so that queues have room. It did not validate better than v2.
  v2 stays the official basis ([ADR 0014](../decisions/0014-twin-v2-stays-official.md),
  [REPORT_v3.md](../../simulation/validation/REPORT_v3.md)).
- **Pilot areas** `izmir_pilot_a` and `izmir_pilot_b` (new), each from one configuration file
  ([guide](../adding_a_pilot_area.md)).
- **An error of v2.0 to know about:** its evening used the factor 1.14 instead of 0.851. `pm_peak_100` is therefore an
  overload scenario; `pm_normal` is the evening.
- **Please check:** the added lights marked ASSUMPTION in both pilot areas, and the joined junction at Köstence Köprüsü.
- **Biggest open question:** today's signal plans are estimates, and the ranking on v3 depends on them.

## Nihat: `edge/`

- **Detection:** recall under synthetic night, rain and fog ([REPORT.md](../../edge/reports/detection/REPORT.md)). The live
  model misses most vehicles in the dark and in heavy rain.
- **New tools:** `edge/scripts/camera_video.py` (annotated clip, people and plates blurred, refuses any output
  folder that is in git) and `edge/scripts/recount_page.py` (a local page to count a window by hand).
  Ready on Demir's Mac: `_local/recount/tekel_morning/index.html`, the seven peak minutes that Claude counted.
- **Cameras:** 69 in the registry; the state of each is in `edge/configs/camera_review.yaml`. New lanes and count lines in
  `edge/configs/roi/` were drawn by Claude; please check them.
- **Counts:** for evidence the offline model is used (recall 0.71 against 0.46 live). The hand counts so far were made by
  Claude. A person should recount one window with the recount page.
- **Needed from you:** p95 latency on the Jetson with TensorRT. The demo shows the value of the development
  computer and says so.

## Ario: `backend/`, `dashboard/`, `mobile/`

- **App (#41):** merged after 15 fixes; CI now analyses, tests and builds the APK. New screen "Pilot areas".
- **Backend:** `/registry` has a new optional section `areas`. Topics and the six pilot ids are unchanged.
- **Dashboard:** whole interface in Turkish (`dashboard/src/lib/tr/`). A test fails when a component text has no Turkish
  entry, so add both. New card "Final results v3.0" reads `results_v3_0.json`. Area selector in the header; areas show recorded runs, not live data.
- **Needed from you:** the Firebase values for a real sign-in on a phone (`mobile/dart_defines.local.json`, never in git).
  Without them the app signs in through the backend.

## Tolga: `hardware/` (nothing was changed there)

- **Needed:** the measured reaction time of the interlock on the real board (limit 35 ms), and one run of the ESP32
  against the contract topics. Until then the demo uses `integration/testbench`, and the slides say so.

## Ayça: `analysis/` (nothing was changed there)

- **Needed:** CO₂, CAPEX and OPEX. Input: delay, fuel and CO₂ per strategy in
  `ai/reports/results_v3.0/strategies.csv` (normal peaks) and `ai/reports/results_v2.0/` (overload, street works).
- **Please do not turn the simulated saving into money without this sentence:** the plans of today are assumed, so the
  saving is relative to an estimate.
