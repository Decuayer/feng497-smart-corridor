# osm_alsancak_v1: integration (Phase 5)

> PLACEHOLDER fixture; relative numbers only. All values measured on 2026-12-10 on the
> development Mac (one process per run), except where marked **estimate**.

## Control modes (`env.control_mode`)

| Mode | Lights driven by the controllers | v1 agents | v0 agents |
|---|---|---|---|
| `six` (default) | the six named contract intersections | **6** | 6 |
| `corridor` | + every light on either corridor route | **12** | 10 |
| `network` | every traffic light in the network | **24** | 29 |

- The six named intersections stay the KPI/reporting points in every mode.
- The emergency green wave pre-clears every controlled light on the EV route.
- In v1, the KPI/EV route (`konak_to_alsancak`) passes 11 lights: 6 are controlled in
  `six`, all 11 in `corridor` and `network`.
- Lights outside the six have no contract id. They are actuated but never appear in
  contract messages (signal_command, emergency_request, system_log_event keep the six
  ids; a log event about another light carries its `tls_id` in `data`).

## Smoke evaluation (seed 1000, scale 1.0, 300 s warm-up + 3600 s)

| Fixture | Mode | Controller | Trips | Unfinished | Teleports | Mean waiting (s) | Mean travel time (s) | Safety violations / drift |
|---|---|---|---|---|---|---|---|---|
| osm_corridor_v1 | six | fixed_time | 3900 | 90 | 0 | 50.4 | 230.7 | 0 / 0 |
| osm_corridor_v1 | six | webster | 3904 | 93 | 0 | 39.2 | 218.6 | 0 / 0 |
| osm_corridor_v1 | corridor | fixed_time | 3900 | 90 | 0 | 50.4 | 230.7 | 0 / 0 |
| osm_corridor_v1 | corridor | webster | 3904 | 81 | 0 | 28.8 | 206.9 | 0 / 0 |
| osm_corridor_v1 | network | fixed_time | 3900 | 90 | 0 | 50.4 | 230.7 | 0 / 0 |
| osm_corridor_v1 | network | webster | 3904 | 77 | 0 | 25.8 | 203.8 | 0 / 0 |
| osm_corridor_v1_am_peak | six | fixed_time | 4861 | 890 | 0 | 275.7 | 647.6 | 0 / 0 |
| osm_corridor_v1_am_peak | six | webster | 4921 | 907 | 0 | 266.5 | 634.8 | 0 / 0 |
| osm_corridor_v1_am_peak | corridor | webster | 4957 | 968 | 1 | 251.8 | 624.1 | 0 / 0 |
| osm_corridor_v1_am_peak | network | webster | 4956 | 779 | 0 | 199.4 | 571.9 | 0 / 0 |

Fixed-time is identical in every mode: lights outside the controlled set run the
same fixed-time plan. The calibrated morning peak saturates its boundary entries in
every case (see `report.md`, "not inserted at end").

## Checkpoint transfer (v0 checkpoints → v1)

Observation size = 5 · k_max + 3 + n_agents. The v0 checkpoints have obs_dim 29
(k_max 4, 6 agents).

| Mode | v1 obs_dim (k_max) | Loads? |
|---|---|---|
| six | 24 (auto k_max 3) | no |
| six | **29 (`env.k_max=4`)** | **yes** |
| corridor | 35 (k_max 4) | no: retrain |
| network | 47 (k_max 4) | no: retrain |

Zero-shot greedy run on osm_corridor_v1, mode six, `env.k_max=4`, MARL config
(300 s warm-up + 1800 s), seed 1000:

| Controller | Mean waiting (s) | Mean travel time (s) | Teleports | Safety violations / drift |
|---|---|---|---|---|
| fixed_time | 42.9 | 204.9 | 0 | 0 / 0 |
| webster | 30.5 | 191.8 | 0 | 0 / 0 |
| v0 DQN `301b_dqn_seed0` | 39.4 | 202.3 | 0 | 0 / 0 |
| v0 IPPO `ippo1h_seed0` | 45.1 | 209.0 | 0 | 0 / 0 |

The v0 policies run safely on v1 but do not beat Webster: fine-tune in `six`,
retrain in `corridor` / `network`.

## Training-time estimates per mode (**estimate**; no training was started)

Measured:
- one random-action episode (simulation + env, no learning), 1 process:

  | Horizon | v0 six | v1 six | v1 corridor | v1 network |
  |---|---|---|---|---|
  | 3600 s | 6.6 s | 6.6 s | 6.7 s | 6.9 s |
  | 1800 s | 3.1 s | 3.7 s | 3.6 s | 3.7 s |

- v0 trainings: IPPO `ippo1h` (300 episodes, 3600 s) 8.6 s/episode, 0.71 h per seed;
  DQN `301b` (150 episodes, 1800 s) 11.6 s/episode, 0.48 h per seed.
- Learning overhead per episode = training minus random episode on v0: IPPO 2.0 s,
  DQN 8.5 s.

ASSUMPTION: the same episode budget as on v0. The learning overhead is bounded below
by "constant" (shared network, fixed batch size) and above by "proportional to the
number of agents" (samples grow with agents).

| Mode | Agents | IPPO, 300 ep × 3600 s, per seed | DQN, 150 ep × 1800 s, per seed | 3 seeds × (IPPO + DQN), sequential |
|---|---|---|---|---|
| six | 6 | ≈ 43 min | ≈ 31 min | ≈ 3.7 h |
| corridor | 12 | ≈ 44–54 min | ≈ 30–52 min | ≈ 3.7–5.3 h |
| network | 24 | ≈ 45–75 min | ≈ 31–94 min | ≈ 3.8–8.4 h |

More agents also make coordination harder, so `corridor` and `network` may need more
episodes than v0 to converge; the table covers the v0 budget only.
