# ADR 0012: One strategy portfolio, with guard and gating as add-ons

- **Status:** Proposed
- **Date:** 2026-12-20
- **Deciders:** Demir Cücü (project manager)

## Context

Results v1.0 compared two learned controllers with fixed-time and Webster plans. That does not answer
what a city should do about a jam: better fixed plans, adaptive rules, learning, holding traffic
back, or changing the street.

## Decision

1. Every strategy has one name, `<base>[@six|corridor|network][+guard][+gate]`
   (`ai/src/corridor_ai/congestion/strategies.py`). Evaluation, live bridge and recordings build the same
   object from it. Settings are in `ai/configs/strategies.yaml`.
2. The **spillback guard** (S4) and **perimeter gating** (S5) wrap any controller. They change which phase
   is *requested*; the PhaseMachine still decides what is shown. The guard works on whole phases,
   because switching off single links inside a green would bypass the safety limits.
3. **S3 uses independent agents with shared weights**, not a central critic (CTDE). What an agent needs to
   see is in its own observation: how full the streets behind its light are, which exits are blocked, and
   the mean load of the neighbouring lights. The pressure reward already charges it for pushing cars into
   a full street, and a light that loses the central link still has what it measures itself. A central critic over 38 lights would also
   need the state of the whole network in every training sample. ASSUMPTION: no CTDE variant was trained,
   so the study cannot say that it would not be better.
4. Street measures (S6) are variants of the twin, not controllers. They are always reported as
   "recommendation, needs a field decision".
5. The package is chosen on the calibration seeds by a rule written down in
   [`docs/congestion/evaluation_plan.md`](../congestion/evaluation_plan.md) before the final runs.

## Consequences

- Guard and gating did not lower the total delay of any strategy on the calibration seeds. They stay
  available in the live demo and appear in the results as ablations, not in the package.
- A learned policy fits one set of lights only. On other lights it is refused, and Webster runs.
