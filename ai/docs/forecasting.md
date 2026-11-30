# 15-min density forecasting (TASK-303, part 1)

*Module:* `ai/src/corridor_ai/forecasting/` · *Config:* `ai/configs/forecasting.yaml` · *Owner:* Demir Cücü

> **Relative improvement on a placeholder fixture, not the real digital twin.** The main backtest uses simulated days of `toy_corridor`. The real network and detector history do not exist yet.

## 1. Data

### 1.1 Why simulated detector data

The IZUM main-artery counts (`izbb-izum-anaarter-arac-sayim-guncel.xlsx`, 28,180 rows, 2020-08 to 2026-10) cannot validate a 15-min forecast:

- **Peak windows only.** They cover 07:00–09:30 and 17:00–20:00, in windows of 15, 30 or 60 min.
- **3 arteries** (Anadolu Cd., Cumhuriyet Blv., Yeşildere Cd.). They do not cover the six pilot intersections.
- **No consecutive 15-min windows.** There is at most one 15-min window per day and series.

As planned, the 15-min forecast is therefore **validated on SUMO detector output**, and IZUM is used for calibration and for a supplementary day-ahead check (§4.3).

### 1.2 Simulated days (`scenario.py`)

| Item | Value | Status |
|---|---|---|
| Fixture | `toy_corridor`, fixed-time control (today's system) | placeholder |
| Days | 28 (2026-03-02, a Monday, to 2026-03-29; synthetic calendar). Each day is a separate SUMO run, 00:00–24:00; day d uses seed 50000 + d | — |
| Demand | Toy OD table × time-of-day multiplier m(t) = night 0.12 + daytime plateau 0.55 + AM peak (08:15, σ 0.9 h) + PM peak (18:15, σ 1.2 h); non-homogeneous Poisson arrivals by thinning | ASSUMPTION (shape) |
| Day-of-week factors | From IZUM: Mon 1.007, Tue 0.992, Wed 0.989, Thu 0.988, Fri 1.025, Sat 0.977, Sun 0.662 | calibrated |
| PM/AM peak height | 0.96, the IZUM tidal ratio (below) | calibrated |
| Noise | Log-normal day factor (σ 0.05); AR(1) on 15-min slots (σ 0.06, ρ 0.8) | ASSUMPTION |
| Incidents | Poisson(1) per day: the right lane of a random arterial approach is closed for 15–45 min between 06:00 and 21:00 (`lane.setDisallowed`). 22 incidents in 28 days (10 in the test days). Ground truth in `manifest_dayXX.json` | synthetic |
| Detectors | One *virtual E2 detector* per approach edge of each agent light (24: eastbound/westbound arterial plus N/S side streets), read every second and averaged per minute. Density = vehicles / (length km × lanes) [veh/km/lane] | — |

**IZUM calibration (`izum_loader.py`).**
- **Day-of-week factors.** Each count is first divided by the mean of its (series, window). The factors are the mean per weekday, normalised to the Mon–Fri mean. Weekend rows are sparse (about 520 each vs about 5,400 per weekday).
- **Tidal peak ratio.** Each direction is counted in one peak only: inbound towards Konak in the morning, outbound in the evening. So a same-direction PM/AM ratio cannot be identified. The ratio used is the outbound PM peak ÷ the inbound AM peak of the same artery: Anadolu 0.965 and Yeşildere 0.954, mean **0.96**. Series with fewer than 100 rows in a period are ignored (e.g. 12 stray AM rows).

**Check.** One simulated day shows the expected double peak: arterial density about 18 veh/km/lane at 08:00 and 24 at 18:00, against 1–2 at night. An incident on Çankaya eastbound raised its density from 19 to 49 veh/km/lane within 10 min, and the queue spilled back to Basmane. In all 28 days there were 0 safety violations and 0 drift.

## 2. Models (`models.py`)

All models forecast the 5-min bin **15 min ahead (h = 3 bins)** for each of the 12 arterial approach detectors. Each forecast uses only data up to the origin; a unit test checks this for every model by blanking all later data.

| Model | Definition |
|---|---|
| `naive` | y[t] |
| `snaive_day` | same slot yesterday, y[t + h − 288] |
| `snaive_week` | same slot one week ago, y[t + h − 2016] |
| `ets` | Additive Holt-Winters ETS(A,N,A) with a daily season (m = 288). α and γ are chosen per detector by grid search (α ∈ {0.05…0.9}, γ ∈ {0.01…0.3}) on the training window's 15-min-ahead MAE. Own numpy recursion; see the note below |
| `gbm` | Pooled `HistGradientBoostingRegressor` (300 iterations, learning rate 0.05). Features: own lags 0/5/10/15/30/60 min, rolling means 15/30/60 min, 15-min trend, the seasonal lags (day, week), halting vehicles, the **upstream and downstream** neighbour detectors on the corridor (level and trend), time of day (sin/cos), day of week, and the detector id (categorical) |

*Deviation from the plan.* ETS is a small own implementation instead of `statsmodels`. With one pass of the recursion, the forecast at every origin follows from the state at that origin, so no refit per origin is needed. The pure-season unit test checks the recursion.

## 3. Backtest protocol (`backtest.py`)

- **Rolling origin, expanding window.** Days 1–14 are the initial training window, and days 15–28 are the test. There is an origin every 15 min: 1,343 origins × 12 detectors.
- **Refit.** Models are refitted at the start of every test day on all earlier data (ASSUMPTION, for compute). Within the day, every origin uses all data up to and including the origin.
- **Metrics.** MAE, RMSE, MAPE and MASE.
  - MAPE only counts bins with actual ≥ 2 veh/km/lane, because MAPE is unstable near zero.
  - MASE is scaled by the in-sample 15-min naive MAE.
  - Results are pooled, per detector, and for the peak periods (07–10 and 16–20).
- **Success criterion (ASSUMPTION).** The best model beats naive and both seasonal-naive baselines on pooled MAE and RMSE. Supporting evidence: per-detector wins, and a paired Wilcoxon test on per-origin errors.
- **Bottleneck alerts.** The alert probability is P(density > 40 veh/km/lane at t + 15 min) from a Gaussian error model. Its σ is the model's RMSE on the previous test days (the first test day uses the in-sample RMSE), so no future errors leak in. Precision, recall and F1 are reported at P ≥ 0.5 and P ≥ 0.3. The 40 veh/km/lane threshold ("heavy congestion") is an ASSUMPTION.

## 4. Results

### 4.1 Simulated detectors (main validation)

> **Fixture: toy_corridor. Relative improvement on a placeholder fixture, not the real digital twin.**

| Model | MAE | RMSE | MAPE % | MASE | MAE, peak periods |
|---|---|---|---|---|---|
| naive | 2.35 | 4.04 | 26.6 | 0.951 | 3.82 |
| snaive_day | 3.35 | 5.84 | 38.6 | 1.356 | 5.95 |
| snaive_week | 2.49 | 4.68 | 26.9 | 1.009 | 4.28 |
| ets | 1.99 | 3.57 | 22.6 | 0.806 | 3.30 |
| **gbm** | **1.77** | **3.27** | **19.8** | **0.718** | **3.00** |

Density is in veh/km/lane. Peak-period RMSE is 4.97 for gbm, against 5.75 for naive.

- **Success criterion: met.** GBM beats all three baselines on pooled MAE and RMSE. It wins on all 12 detectors against each baseline (MAE), and the paired Wilcoxon p-value is below 10⁻¹²⁰ against each baseline. Against naive, MAE is −25 % overall and −21 % in the peaks.
- **Seasonal-naive is weak here.** The incidents and the day noise make "same time yesterday" a poor guess, and the persistence of the current state matters more 15 min ahead.
- **Bottleneck alerts: weak.** There are only 54 events above the threshold (target bins over 14 test days). Most of them are incident-driven jams, which the models cannot foresee before they start.
  - `naive` reaches precision/recall 0.37/0.37 at P ≥ 0.5: it "alerts" once the jam has already formed.
  - `gbm` and `ets` are more precise (0.28–0.36) but find only 7–9 % of the events, because they pull extremes towards normal levels.
  - The incident-aware classifier (§4.2) addresses this.

Full tables (per detector, alerts at both levels): `ai/runs/forecasting/toy_28d/backtest/summary.md`. Raw forecasts: `forecasts.npz`.

### 4.2 Incident-aware bottleneck alerts (`alerts.py`)

> **Fixture: toy_corridor. Relative improvement on a placeholder fixture, not the real digital twin.**

A direct **exceedance classifier** (`HistGradientBoostingClassifier`) estimates P(density > 40 veh/km/lane in 15 min).
- **Detector state:** short memory only, up to 30 min, so the model can run online after 35 min. Inputs are density lags, rolling means, trend, halting vehicles, and the upstream and downstream neighbours.
- **Time of day.**
- **Incident state from the log.** An edge camera reports each incident (ASSUMPTION: 60 s detection and clear delays, every incident detected). The features are:
  - whether an incident is active on this approach;
  - hops to the nearest active incident **downstream in the same direction** (queues spill back over several intersections);
  - minutes since detection;
  - minutes since a clear within the last 30 min (the queue still dissolving).

**Evaluation.** The same rolling origins as §3 are used, with a daily refit and only data up to the origin. There are 54 events. 38 of them fall during, or up to 30 min after, a detected incident here or downstream.

| Method | P ≥ | Precision | Recall | F1 | Onsets anticipated 15 min ahead |
|---|---|---|---|---|---|
| naive, Gaussian (§4.1) | 0.5 | 0.37 | 0.37 | 0.37 | 0/19 |
| gbm, Gaussian (§4.1) | 0.5 | 0.36 | 0.07 | 0.12 | 0/19 |
| classifier, **no** incident features | 0.5 | 0.50 | 0.15 | 0.23 | 0/19 |
| **classifier + incident features** | 0.5 | **0.70** | 0.30 | **0.42** | 1/19 |
| **classifier + incident features** | 0.3 | 0.57 | 0.37 | **0.45** | 2/19 |

- **Effect of the incident features.** They raise F1 from 0.23 to 0.42 (from 0.12 for the Gaussian GBM). Precision is 0.70: 7 of 10 alerts are followed by heavy congestion.
- **Onsets remain hard.** Anticipating the **onset** of a jam 15 min ahead stays rare (1–2 of 19). Most hits come once the queue is building or spilling back.
- **Small sample.** There are only 54 events over 14 test days, so these figures are uncertain.

**Online use.** `forecasting/online.py` runs the final classifier, fitted on all 28 days (`alerts/clf_inc.joblib`, local only), inside the synthetic-log scenarios. It emits `forecast_alert` events, which the LLM fact sheet turns into `forecast` facts (`docs/llm_agent.md`).
- The 28-day training data contains **lane closures only**. Online, only `lane_blocked` detections therefore feed the incident features (ASSUMPTION).
- Before this restriction, accident scenarios produced 35 alerts, and none of them was followed by an exceedance: a stopped car is passed in the other lane on this placeholder.
- Online precision on the 20 synthetic scenarios: 32/56 verifiable alerts (57 %). For alerts after a lane closure it is 29/42.

### 4.3 Supplementary: IZUM day-ahead counts (real data)

This is **not a 15-min forecast**. It forecasts the next day's count in each of the 16 IZUM peak-window series that have ≥ 200 days of data, for every day of the last year (2025-10-24 to 2026-10-23, 3,112 scored forecasts). GBM features: last available count, same weekday (≤ 4 weeks back), 28-day mean, weekday, month and series id. The model is refitted every 30 days.

| Model | MAE (veh/h) | RMSE | MAPE % |
|---|---|---|---|
| naive (last available day) | 604 | 1403 | 20.3 |
| snaive_week | 433 | 1280 | 15.5 |
| **gbm** | **407** | **990** | **14.4** |

The weekly pattern dominates real day-to-day variation, which is consistent with the calibrated day-of-week factors.

## 5. Limitations

- The main validation uses simulated detectors on a placeholder network, with demand calibrated only in its day-of-week and peak-ratio shape. It must be repeated on the real twin and on real detector or camera data (`edge/`, Nihat Efe).
- The toy fixture's fixed-time plan is untuned, so its peak densities are higher than with a better controller.
- 28 days is short. Seasonal-naive-week has only 2–3 previous weeks to draw on, and month or holiday effects are absent.
- The alert threshold and error model are ASSUMPTIONS. Incident-aware alerts (§4.2) depend on camera detections and were trained on lane closures only; stopped-vehicle accidents need their own data.
- The IZUM day-ahead check covers different roads (the 3 arteries), not the pilot corridor.

## 6. Reproduce

```bash
export IZUM_COUNTS_PATH=/path/to/izbb-izum-anaarter-arac-sayim-guncel.xlsx   # not committed
python -m corridor_ai.forecasting.scenario --name toy_28d --jobs 10          # ~70 s, 28 days
python -m corridor_ai.forecasting.backtest --data ai/runs/forecasting/toy_28d --izum   # ~25 s
python -m corridor_ai.forecasting.alerts --data ai/runs/forecasting/toy_28d            # ~50 s
```
