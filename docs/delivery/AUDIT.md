# System audit (from 2026-12-24)

Checked against the running demo stack (`make demo`). Severity: **high** = wrong or misleading in the presentation, **medium** = confusing or weak, **low** = cosmetic. Status: fixed, open, blocked.

| Id | Area | Finding | Severity | Effect on the presentation | Evidence | Fix | Status |
|---|---|---|---|---|---|---|---|
| A01 | mobile | The app of PR #41 did not compile its tests, had no icons, no CI and unlabelled data | high | App could not be shown | `flutter analyze` 20 issues, both test files failed | PR #41 | fixed, merged |
| A02 | edge tests | Three tests depend on the speed of the runner or the clock | medium | Red CI at random | CI runs of #39, #41, #42 | PR #40 bounds the count by the measured run time (merged 24 Dec; the old bound failed once more in CI of #52 just before), PR #42 the other two. Left over: the lower limit, 7 pictures in 2 s, can still fail on a very slow runner; a count-based version is tested locally and not in the repository | fixed; low risk left |
| A03 | briefing | Every start reported one `fallback_webster_engaged` warning per light | medium | Briefing looked like a failure | Briefing of 03:41 | First contact is info; one alert per outage, in words | fixed |
| A04 | dashboard, Camera → twin | Raw SUMO edge ids, empty lane panel, no time series | medium | Not understandable | Screenshot | Street names, counted minutes, real against simulated | fixed |
| A05 | dashboard, Results | No entry point for a non-expert | medium | Audience lost | Screenshot | "The results in one minute", built from the results file, with the missed targets | fixed |
| A06 | dashboard | Page texts are English only; the language button changes the tab names and the title | medium | Mixed languages in a Turkish demo | `dashboard/src/lib/i18n.ts` | whole interface translated (`dashboard/src/lib/tr/`), checked by `tests/turkish.test.ts` | fixed |
| A07 | demo cameras | Only SYNTHETIC cameras could be shown; recorded counts could not be selected | medium | No real data on screen | Camera fleet table | Source `recorded_izum` (DRAFT contract): the Tekel camera replays its real session, labelled RECORDED with date and time | fixed |
| A08 | forecast (TASK-303) | Tested on the toy network only | medium | Claim without evidence for Izmir | [Backtest on real IZUM counts](../../ai/reports/forecast_izum/REPORT.md) | Day-ahead peak counts: clearly better than the last count, no clear difference to the same weekday. The 15-min forecast cannot be tested on this data | fixed, with that limit |
| A09 | API | Rights per role | – | – | Every GET answers 401 without a login; every write answers 401 without a login and 403 for a viewer | none needed | checked |
| A10 | containers | Errors or tracebacks in the logs | – | – | None in backend, bridge, controllers, briefing, dashboard, fake camera; the broker warns that its password file is not owned by root | none needed | checked |
| A11 | dashboard, Results and Overview | Side streets +69.9 % (interval +35 to +105) read "no clear difference", because the corrected p is 0.076 | high | A cost of the recommended strategy looked harmless | `results_v2_0.json`, side_street vs B0 | Such changes now read "likely worse/better, not proven"; the one-minute summary gives the number and the clear +133 % against B1. Verdicts unchanged | fixed |
| A12 | fresh clone | `make demo` from a new clone of `develop` (`769df93`) on other ports | – | – | Ready after 98 s, `make demo-check` passes, no error in the logs. Learned policies need `make checkpoints` and say so | none needed | checked |
| A13 | dashboard, other tabs | Congestion, Before / after, Green wave, System performance opened and read | low | – | Screenshots; sources named on every card | "What is real" now names RECORDED | checked |
| A14 | MQTT broker | The proposal's limit (at least 500 messages per second) had never been measured | medium | Question without an answer | [mqtt_throughput.json](../../integration/bench/mqtt_throughput.json) | Benchmark script; 2,000 messages/s of 2.2 kB arrive without loss (QoS 1, development computer, no logins) | fixed |
| A15 | edge | No synthetic night, rain or fog images, although objective 3.4 names them | medium | Objective without a result | `edge/docs/dataset.md` | Recall measured on 369 test photos with synthetic night, rain and fog (`edge/reports/detection/REPORT.md`) | fixed |

## Proposal objectives

Status words: **met**, **partial** (works, but a limit or part is missing), **not met**, **pending** (another member's work, not started in the repository). Targets are those of the proposal; every figure is a simulation unless stated.

| Objective | Status | Evidence | What is missing |
|---|---|---|---|
| 3.1 SUMO network from OSM | met | `simulation/scenarios/izmir_twin_v2` | Signal plans are estimates; the municipality has not published its own |
| 3.1 TraCI integration (phases, speed, waiting, fuel) | met | `ai/src/corridor_ai/sim`, `corridor_twin` | – |
| 3.1 O/D demand and scenarios (rush hour, accident, emergency) | partial | [REPORT_v2.md](../../simulation/validation/REPORT_v2.md) | GEH below 5 in 38 % of the morning intervals (wanted 85 %); no evening counts exist |
| 3.2 MARL (PPO, DQN) with a delay and stops reward | partial | [Results v2.0](../../ai/reports/results_v2.0/REPORT.md) | Trained and tested, but no learned policy beats re-timed fixed plans: best +16 % delay (S3) in the evening peak |
| 3.2 Emergency green corridor, current and next two lights | partial | Results v2.0, emergency table | −45 % in the evening peak against today's plans without a green wave; target −50 % |
| 3.2 Prediction and LLM briefings | partial | [Forecast backtest](../../ai/reports/forecast_izum/REPORT.md), `ai/README.md` | 15-minute horizon tested on simulated data only: the public counts are too coarse |
| 3.3 Backend (FastAPI, MQTT, WebSocket, REST) | met | `backend/`, end-to-end tests in CI | Jetson input is replaced by the edge code on a Mac |
| 3.3 BPR routing service | partial | `POST /route/recommend` | Recommends a split; it does not reroute simulated traffic |
| 3.3 Operator dashboard and KPIs | met | `dashboard/`, this audit | – |
| 3.4 Camera collection and synthetic weather images | done (weather is simulated by image processing) | `edge/reports/flows/`, `edge/reports/detection/weather.json` | A15 |
| 3.4 YOLOv8-nano, under 85 ms per frame | partial | [benchmark.json](../../edge/reports/detection/benchmark.json) | Met on the development Mac (p95 15.7–19.8 ms); no Jetson or TensorRT measurement |
| 3.4 Detection and queue estimation | partial | `edge/reports/flows/`, `edge/reports/detection/REPORT.md` | Finds 71 % of the vehicles; no fire-truck class; queue in metres is an estimate |
| 3.5 V2I radio with HMAC/AES | pending | Message format and checks run in `integration/testbench` | Radio hardware: Tolga |
| 3.5 ESP32 relay board | pending | Simulated controller in `integration/testbench` | Hardware: Tolga |
| 3.5 Interlock and watchdog, under 35 ms | pending | Rules tested in software only | Measurement: Tolga |
| 3.6 Queueing models | pending | – | Ayça |
| 3.6 Webster timing | partial | B1 plans in results v2.0 use Webster on simulated flows | Field saturation flows and the report: Ayça |
| 3.6 Cost and benefit | partial | Yearly estimate in `docs/congestion/RECOMMENDATION.md` | CAPEX and OPEX: Ayça |

| Task | Acceptance criterion | Status |
|---|---|---|
| TASK-301 | Multi-agent learning with the given state, action and reward, trained in PyTorch; loss and reward in TensorBoard | Criterion met (logs in `ai/runs/`, local). It does not beat re-timed fixed plans |
| TASK-302 | Emergency travel time at least 50 % shorter over 3 km; safe return to normal control | **Partial**: −45 %; safe return met, 0 safety violations in 1,872 runs |
| TASK-303 | 15-minute forecast validated; the language model writes anomaly and accident summaries from the logs | Met on simulated data. On real IZUM counts only a day-ahead forecast can be tested: 33 % less error than the last count, no clear gain over the same weekday |

Still to audit: every number on the dashboard against its source file (automatic check planned with the evidence pack, M7).
