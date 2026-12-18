# ADR 0008: Recorded camera flows may calibrate the twin's simulated demand, nothing else

- **Status:** Proposed (in use; to be reviewed by Öykü, Nihat, Ario and the team)
- **Date:** 2026-12-18
- **Deciders:** Demir Cücü (project manager); simulation/ and edge/ changes authorised by him
- **Extends:** [ADR 0006](0006-live-camera-observability.md), which stays valid unchanged

## Context

The edge now counts the vehicles that **pass** each lane of the `tekel-meydani` camera (tracking +
count lines, [edge/docs/flow_counting.md](../../edge/docs/flow_counting.md)), in 1- and 5-minute
bins. These are the first observations inside the pilot area that the digital twin
`izmir_twin_v1` can be compared with: until now its demand rested on two IZUM count points
outside the camera's view and on assumptions. The story of the project is "camera → twin → AI".
That link must not turn into "camera → signals". ADR 0006 forbids that, and validation happens
only in simulation and hardware-in-the-loop.

## Decision

1. **One permitted use.** Recorded camera flows (veh/h per lane, per bin) may set the
   **simulated demand** of the twin: the routeSampler counts of a `camera_calibrated_<date>_<session>`
   scenario, built offline by `simulation/` from the session files the edge wrote
   (`flows_5min.jsonl`), and the "live twin" mode. In live twin mode the demand of the *simulation*
   follows the latest completed bins.
2. **Never control.** Camera data never reaches `control/...`, `ai/control`, the command gateway,
   a controller's observation or reward, the emergency logic or the KPI tiles. The controllers
   see only what the simulation produces, as today. The only path is: camera bins → demand file /
   demand setter of the SUMO process → vehicles in the simulation.
3. **Same safety layer.** Every signal in every mode is set by the PhaseMachine within the project
   limits (min green 10 s, max green 60 s, yellow 3 s, all-red 1 s, no conflicting greens);
   camera-calibrated demand changes nothing in that path.
4. **Labelled.** Scenarios and results from camera-calibrated demand say so in their name and
   their report (data source, date, session, coverage, seeds). A bin observed for less than half
   its length (`flow_veh_h: null`) is not used.
5. **Tested.** A test feeds camera observations (with `flow`) into the backend and the live-twin
   path and asserts that no `control/...` message, controller decision or signal command depends
   on them (`backend/tests/test_cameras.py::test_camera_data_never_changes_control_state`, the
   live-twin isolation tests `ai/tests/unit/test_live_demand.py` and
   `ai/tests/integration/test_bridge_control.py::test_live_twin_adds_simulated_vehicles_and_signals_stay_safe`).
6. **Offline first.** The calibrated scenarios come from recordings, not from a running stream;
   the live twin mode reads the backend's stored bins (REST), never the camera server directly.

## Alternatives considered

- **Feed camera queues to the controllers (as `queue_telemetry`):** rejected by ADR 0006 and
  still rejected: unverified mapping, estimated queues, and the project validates only in
  simulation.
- **Use camera flows only in the report, never in the simulation:** safe, but the twin would keep
  demand that nobody has checked inside the area, and the presentation could not show the link.
- **Calibrate from live data without recordings:** not reproducible, and it would need the
  camera server for every rebuild.

## Consequences

- `simulation/` gains a `camera_calibrated_*` scenario per recorded session; its GEH on the
  camera lanes is part of the validation report.
- The dashboard's "Camera → twin" view shows camera flows and the twin's flows on the same lanes
  in two labelled columns (ADR 0006 rule 3).
- Any future step from "simulated demand" to "signal control" needs a new ADR and everything that
  ADR 0006 lists as required first.
