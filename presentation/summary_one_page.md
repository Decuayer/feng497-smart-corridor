# Izmir Smart Corridor: one-page summary

FENG 497 capstone, Izmir University of Economics. All results are from a **computer
simulation** (SUMO digital twin) and a software testbench. Nothing was tested on a real traffic
light.

## Problem

The Alsancak–Konak corridor has fixed-time signals that do not react to traffic, and emergency
vehicles lose minutes at red lights. The proposal set targets against today's fixed timing:
shorter travel and waiting times, less CO₂, emergency trips at least 50 % faster, and zero
safety violations.

## Approach

- **Digital twin** (`simulation/`): the OpenStreetMap network of the corridor with its 24
  signalised junctions, demand calibrated from IZUM counts, ESHOT buses, an incident scenario.
- **Controllers** (`ai/`): fixed-time (today), Webster (classic adaptive), and two learned
  multi-agent controllers, DQN and IPPO. A safety layer (the phase machine) checks every signal
  change: green 10–60 s, yellow 3 s, all-red 1 s, never conflicting greens.
- **Emergency green corridor:** a signed V2I request from the ambulance; the lights on its route
  turn green ahead of it ("green wave") and recover afterwards.
- **Camera** (`edge/`): the public IZUM stream at Tekel Meydanı is read with one connection.
  Vehicles are detected (YOLOv8n, fine-tuned with ambulances), tracked and counted per lane.
  Camera counts may only set how many vehicles enter the twin (ADR 0008). They never choose a
  signal phase. Recorded session 2026-12-18 12:00 (11 min; the server guard ended it): 344 and
  184 veh/h on the two lanes; the twin meets GEH < 5 in 7 of 9 bins on the second lane and 0 of 9
  on the first, where the IZUM profile alone already carries about 980 veh/h. On that scenario
  DQN cuts waiting by 5.5 % against fixed timing (p 0.037).
- **Operator dashboard** (`dashboard/`, `backend/`): live control of the simulation, a
  before/after replay, the green-wave time–space diagram, and results with a scorecard.

## Results (held-out seeds 1000–1009, 1 h each, 400 runs; `ai/reports/results_v1.0/`)

| Proposal KPI | Target | Best measured (scenario) | Status |
|---|---|---|---|
| Travel time, peak | −30.6 % | DQN −3.6 % ± 1.7, IPPO −4.3 % (morning peak) | partial |
| Waiting at lights | −35.3 % | DQN −12.4 % ± 6.2, IPPO −15.5 % (morning peak) | partial |
| CO₂ | −20 % | DQN −2.3 % ± 1.1 (morning peak) | partial |
| Emergency transit | ≥ −50 % | −19.8 % at normal demand, −23.2 % at ×1.5; empty-corridor ceiling 34 % | partial |
| Edge latency | < 85 ms | p95 15.7 ms (development laptop, not Jetson) | partial |
| Safety violations | 0 | 0 in all runs | **met** |
| Fail-safe response | < 35 ms | in progress: Tolga (hardware) | pending |
| Queueing, CAPEX/OPEX | report | in progress: Ayça (analysis) | pending |

"Partial" means: right direction and statistically clear (paired Wilcoxon p < 0.05), but the
target was not reached. The AI clearly helps only in the morning peak. In the evening peak, at
base demand ×1.0 and ×1.5 and in the incident scenario, the difference to fixed-time is not
significant for DQN (IPPO: −8.7 %, p 0.049 in the incident).

Detection: ambulances went from not detectable to AP50 0.85 (recall 0.80) on held-out public
images, while cars got slightly worse (AP50 0.59 → 0.50). Fire trucks have no training data
yet.

## Limitations

- **The twin carries only part of the counted traffic** (about a quarter to half at the IZUM
  stations) before its junctions gridlock. GEH < 5 is not reached against the full counts.
  Results are relative, on the model.
- Signal plans are estimated with Webster; the municipality's field plans were not available.
- One camera, at one junction. The flow-count accuracy against a hand count is still open.
- The 15-min forecast was not rerun on the twin. Edge latency was not measured on the Jetson.

## Next steps

1. Junction capacity of the twin (turn lanes at the large squares), then the full counts.
2. Field signal plans and more count points (more cameras with lane zones).
3. Hand-counted accuracy of the Tekel flows; fire-truck training data.
4. Hardware-in-the-loop with the ESP32 interlock (Tolga), analysis and costs (Ayça).
5. The green wave: even with every light green on an empty road the ambulance cannot be more than
   34 % faster at normal demand on this route, so the 50 % target needs a different measure
   (e.g. a dedicated lane), not only signals.
