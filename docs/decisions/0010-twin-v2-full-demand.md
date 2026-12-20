# ADR 0010: `izmir_twin_v2` with the full observed demand is the project's twin

- **Status:** Proposed
- **Date:** 2026-12-19
- **Deciders:** Demir Cücü (project manager); `simulation/` is Öykü's module, changes authorised by him

## Context

`izmir_twin_v1` runs at a fraction of the counted traffic, because the network locked up above it.
Its results say little about the real rush hour.

## Decision

1. `simulation/network/izmir_twin_v2` is used for the congestion study, the live demo and results
   v2.0. It carries 100 % of the counted traffic after 16 documented network fixes
   (`simulation/network/izmir_twin_v2/FIXES.md`). v1 stays in the repository for results v1.0.
2. Phase plans and camera lanes in `shared/contracts/registry/` are exported from v2. The 24 lights
   keep their ids. The 14 further lights of v2 have no id: they are controlled inside the
   simulation, get no `signal_command`, and only `sim_metrics` names them (by SUMO id).
3. The ai-bridge runs v2 fixtures only. The old scenario names (`base`, `am_peak`, `pm_peak`,
   `incident`, `live_camera`) stay valid and map to v2 scenarios.

## Consequences

- Checkpoints trained on v1 do not fit v2. They are refused, and Webster runs with a notice.
- The validation does not meet every target (GEH, two speeds): see
  `simulation/validation/REPORT_v2.md`. Comparisons between strategies on the same twin are the
  valid use; absolute forecasts are not.
