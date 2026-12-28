# ADR 0011: Live control of the study's strategies, live measurements and a shadow baseline

- **Status:** Proposed (extends ADR 0009)
- **Date:** 2026-12-19
- **Deciders:** Demir Cücü (project manager); backend changes authorised by him in Ario's module

## Decision

1. `ai/control` gets the strategies of the congestion study (`optimised_fixed`, `actuated`,
   `max_pressure`, `marl_v2`) with two switches (`guard`, `gate`), and the commands `set_demand`
   (60–130 %), `inject_incident`, `clear_incident` and `set_shadow`. Roles, audit, rate limit and
   schema checks are those of ADR 0009. All of them act on the simulation.
2. A controller switch takes effect **light by light**: a light in yellow or all-red finishes that
   change first. (Before, the switch waited for a second in which no light was changing. With 38
   lights that second hardly ever comes.) The PhaseMachine keeps every limit.
3. `ai/metrics` (`sim_metrics`, 1 Hz) carries what the running twin measures. It is simulation
   output (`synthetic: true`, checked by the backend), for display only: the AI cannot read the
   topic and nothing feeds it back into control.
4. The **shadow baseline** is a second SUMO in a child process, with today's plans (B0), the same
   demand, seed and operator actions, in lock-step. Switching it on starts the simulation again, so
   that both runs begin together. When the live run changes its strategy, delay and CO₂ count from
   zero in both, so a strategy is never credited with the savings of the one before. If the shadow
   fails, the live run goes on without it.
5. `GET /system/performance` returns only what the backend timed or counted, or what the broker
   reports in `$SYS`. A value that was not measured is null.

## Consequences

- The shadow needs a second CPU core.
- The bridge → backend time compares two clocks: it is valid on one machine only.
