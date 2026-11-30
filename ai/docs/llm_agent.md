# LLM decision support (TASK-303, part 2)

*Module:* `ai/src/corridor_ai/decision_support/` · *Config:* `ai/configs/llm.yaml` · *Owner:* Demir Cücü

> **Synthetic logs from the placeholder `toy_corridor` fixture. They are not the real digital twin or real system logs.** The `system_log_event` schema is DRAFT until Ario confirms it.

## 1. Goal and acceptance

The agent writes short operator briefings and alerts from system logs. These include anomaly and incident summaries. Briefings must stay grounded in the logs: no invented intersections, times, numbers or events.

Acceptance is measured on 20 synthetic scenarios:
- **Incident recall ≥ 0.9.** An injected incident counts as reported if an alert has the right intersection id, a time range that overlaps the incident (2-min tolerance), and cites an incident fact. The 0.9 threshold is an ASSUMPTION.
- **0 ungrounded items** in every final briefing.
- **Adversarial tests:** invented content must be rejected (see §4).

## 2. Synthetic logs (`synthetic_logs.py`)

Each scenario is one 1.5-h SUMO run on `toy_corridor` with fixed-time control and 302 preemption. The 20 scenarios have seeds 60000–60019.

| Source | Events | Status |
|---|---|---|
| **Injected incidents.** 1–2 per scenario, each on a different intersection's arterial approach, lasting 10–30 min. Two kinds: `accident` (a car is stopped in its lane with `vehicle.setStop`) and `lane_closure` (the right lane is closed with `lane.setDisallowed`) | A simulated camera reports `accident_detected` or `lane_blocked`, then `lane_cleared`, after a delay of 20–90 s. ASSUMPTION: every incident is detected | ground truth in `manifest.json` |
| **Emergency vehicles.** 0–2 per scenario on the KPI corridor, handled by the 302 `PreemptionManager` | `emergency_request_received`, `preemption_started/ended`, `recovery_completed` | simulated |
| **Queue monitor** on all 24 approaches (measured, not injected) | `queue_threshold_exceeded` when the halting queue stays ≥ 8 veh/lane for 60 s; `other`/`queue_normal` when it stays ≤ 4 for 120 s | thresholds are ASSUMPTIONS |
| **Sensor faults** (log only; with probability 0.3 per scenario) | `sensor_offline` / `sensor_online`. The queue monitor ignores that approach meanwhile | synthetic |

- Every event is schema-valid and has `synthetic: true`.
- Timestamps are local Izmir time (+03:00) from the scenario's start label, which is drawn from 06:30 to 17:30. Demand is constant, so the label is only a clock (ASSUMPTION).
- Totals: 553 events, 32/32 incidents injected, 17 emergency vehicles, 5 sensor faults, 0 safety violations, 0 drift. Generation takes 7 s with 10 jobs.

## 3. Pipeline

1. **Fact sheet (`facts.py`).** This is deterministic, and the model sees only this, never the raw logs.
   - Events are paired by correlation id into facts F1, F2, …
   - F1 describes the log window and the counts. The other facts are accidents, lane closures, congestion episodes (merged if less than 10 min apart), emergency-vehicle runs, sensor faults, and any other warning.
   - Each fact keeps its event ids, intersection ids, HH:MM times and numbers (durations, peak queue, preempted intersections, recovery).
2. **Prompt (`prompts.py`).** It sets temperature 0 and JSON mode, with these rules:
   - use only the facts;
   - cite facts inline as `[F3]`;
   - copy names, times and numbers exactly, without computing new numbers;
   - give one alert per incident, emergency vehicle and sensor fault.

   The output shape is `{summary, alerts: [{intersection_id, severity, time_range, fact_ids, text}]}`.
3. **Grounding validator (`grounding.py`).** Each text field is checked only against the facts it cites:
   - the fact ids exist, and every text cites at least one;
   - **places:** pilot intersections (by name, ASCII spelling or id) must appear in a cited fact. Other Izmir places from a gazetteer (Bornova, Karşıyaka, …) and any "X Street / X Kavşağı / X junction" that is not a pilot intersection are rejected;
   - **times and dates:** HH:MM must be within 1 min of a cited fact's time, also inside ISO timestamps. A date must equal the log date;
   - **numbers:** each must match a cited fact (abs 0.5 or 2 %) or be a count of the cited facts;
   - **event claims:** words for accidents, closures, emergency vehicles, sensor faults and queues need a cited fact of that kind. Events outside the log vocabulary (fire, injuries, police, weather, …) are rejected;
   - **alert fields:** `intersection_id` must be a registry id that appears in the cited facts, `severity` must be info/warning/critical, and `time_range` must be grounded.
4. **Retry and fallback.** On failure there is one retry, with the validator errors fed back. After that, or if the provider is unreachable, the **template briefing** is used. The template is built only from fact fields and always passes the validator. The result records the attempts, the per-attempt reports, the fallback reason and the latency.

**Providers (`llm_client.py`).** These use the standard-library HTTP client, with no SDKs. They are selected by `LLM_PROVIDER` in `.env`:
- `template`: no model. Tests use it, and it is the fallback.
- `ollama` (the default): a local server (`OLLAMA_BASE_URL`, `LLM_MODEL`).
- `openai_compatible`: any `/chat/completions` endpoint (`LLM_API_BASE`, `LLM_API_KEY`). There is no default URL, so nothing leaves the Mac unless you set one. The key is read only from the environment, and a key in the YAML file is rejected.

## 4. Tests

- **Unit tests (27, no SUMO or model):** fact pairing, the ongoing incident, the template and a paraphrased LLM-style briefing passing, and **13 adversarial cases**:
  - Bornova;
  - an invented boulevard;
  - a wrong time;
  - an uncited number;
  - an unknown fact id;
  - a wrong `intersection_id`;
  - an invented id;
  - a wrong `time_range`;
  - an accident claimed for a lane closure;
  - injuries;
  - fire;
  - a place that is not in the cited fact;
  - a wrong date.

  "Fire truck" is not counted as a fire. Further cases cover format errors, retry with error feedback, the template fallback after a failed retry or a provider error, the Ollama and OpenAI-compatible payloads (fake transport), config and env overrides, and recall scoring.
- **Integration tests (2, SUMO):** one scenario each for an accident and a lane closure. They check that events are schema-valid, that the detection is at the right intersection with the right correlation id, and that the template reports the incident with the correct kind.

## 5. Results

> **Synthetic logs from the placeholder toy_corridor fixture; not the real digital twin or real system logs.**

Both models ran locally on Ollama 0.40.7 on an M4 Pro (24 GB), with temperature 0 and `think: false`.

| Provider | Incident recall | Kind correct | EV recall | Sensor faults | False incident alerts | Ungrounded (final) | First attempt passes | Retries / fallbacks | Mean (median) s per briefing |
|---|---|---|---|---|---|---|---|---|---|
| template (no model) | 32/32 | 32/32 | 17/17 | 5/5 | 0 | 0 | – | – | < 0.1 |
| **qwen3:4b-instruct** (2.5 GB) | **32/32** | **32/32** | 15/17 | 5/5 | 0 | **0** | **18/20** | 2 / 0 | 13.5 (10.7) |
| qwen3:8b (5.2 GB) | 31/32 | 31/31 | 13/17 | 5/5 | 0 | 0 | 14/20 | 6 / 1 | 23.6 (16.8) |

- **Both models meet acceptance**, and `qwen3:4b-instruct` is better on every measure. It is the default model in `llm.yaml`.
- **Retries.**
  - 4B: once for an uncited number, once for an alert placed at an intersection that was not in its cited fact.
  - 8B, mostly a contract error: for a run that preempted all six intersections, it wrote all six ids into `intersection_id`. Its one fallback came from writing "preemptions" while citing only the log-window fact.
- **Misses** (not hallucinations): the models sometimes merge or skip emergency-vehicle alerts.
- **What the validator cannot see.** It is lexical. In one 4B briefing a corridor-wide alert says "Two emergency vehicles … between 17:52 and 17:56", but only one was in that window: "two" is a word, not a digit. Severities also sometimes differ from the prompt rules (e.g. an emergency vehicle marked "warning"). Operators should read briefings as summaries; the cited facts stay authoritative.
- **Validator fixes found during this run.** Two of my own checks were too strict and are now fixed, with regression tests:
  - The road-name rule read "Alsancak Station and five other intersections" as an invented place.
  - The scorer counted a corridor-wide "0 accidents" alert as a false incident alert.

  The table shows the rerun after these fixes.

### 5.1 With incident-aware forecast alerts (`synthetic_v2`)

The same 20 scenarios (same seeds) are run again, now with the online incident-aware classifier (`forecasting/online.py`). It emits 66 `forecast_alert` events; 32 of the 56 that could be checked were followed by a real exceedance 15 min later.
- **Fact sheet:** each alert becomes a `forecast` fact, e.g. "Forecast alert at 18:05: density on the eastbound approach of Lozan expected above 40 veh/km/lane by 18:20 (within 15 min; probability 95 %, now 28)".
- **Validator:** prediction words ("forecast", "predicted", "expected to", "probability") need a cited forecast fact.
- **Template:** one alert per forecast fact. Alerts are ranked by kind (incidents, emergency vehicles and sensor faults, forecasts, congestion), so the cap of 15 drops congestion episodes first.

| Provider | Incidents | EVs | Sensor faults | Forecast alerts | False incident alerts | Ungrounded | First attempt passes | Retries / fallbacks | Median s |
|---|---|---|---|---|---|---|---|---|---|
| template | 32/32 | 17/17 | 5/5 | 63/66 | 0 | 0 | – | – | < 0.1 |
| **qwen3:4b-instruct** | 31/32 | 14/17 | 5/5 | 46/66 | 0 | **0** | 18/20 | 2 / 2 | 17.3 |

**Time-range fix.** In the first run on these logs, 9 of 20 first attempts failed because forecast alerts had a single time. The model either wrote it alone or computed "now + 15 min", which was not in the facts. The forecast fact now states its target time ("by 18:20") as its end, and a single "HH:MM" is accepted as a time range. After this fix 18/20 first attempts pass.

## 6. Limitations

- The logs are synthetic, with idealised detection: every incident is reported, with clean correlation ids. Real logs will have missed or duplicated detections and clock skew.
- The validator is lexical. It catches invented entities, times, numbers and listed event words, but not every wrong causal claim (e.g. "X caused Y").
- The gazetteer of non-pilot places is finite (ASSUMPTION).
- Forecast alerts come from a classifier trained on lane closures only (`docs/forecasting.md` §4.2). The model sometimes merges several forecast alerts into one alert, or skips them (46/66 reported).

## 7. Reproduce

```bash
python -m corridor_ai.decision_support.synthetic_logs --name synthetic_v1 --jobs 10
python -m corridor_ai.decision_support.evaluate --logs synthetic_v1 --provider template
# with forecast alerts: fit the alert model first, then generate synthetic_v2
python -m corridor_ai.forecasting.alerts --data ai/runs/forecasting/toy_28d
python -m corridor_ai.decision_support.synthetic_logs --name synthetic_v2 --jobs 10
LLM_MODEL=<model> python -m corridor_ai.decision_support.evaluate --logs synthetic_v1 --provider ollama
```
