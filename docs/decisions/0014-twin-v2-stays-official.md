# ADR 0014: Twin v2 stays the basis for ranking strategies; v3 is for queue lengths

- **Status:** Proposed
- **Date:** 2026-12-24
- **Deciders:** Demir Cücü (project manager); reviewer: Öykü (simulation)

## Context

`izmir_twin_v3` covers more streets, so queues have room to grow. It was planned as the new basis for the results.
Two findings speak against that:

- It did not validate better than v2 on fresh seeds ([REPORT_v3.md](../../simulation/validation/REPORT_v3.md)).
- Its ranking of the strategies flips with one modelling choice: whether the demand is fitted to the capacity of
  today's assumed plans ([tuning_v3.md](../delivery/tuning_v3.md)). On v2 the direction survives the same test.

## Decision

1. Strategies are compared on `izmir_twin_v2`. Results v3.0 use new held-out seeds there, with the corrected
   evening factor and with a demand that does not depend on today's plans.
2. `izmir_twin_v3` reports how long queues get and where. It is not used to say which strategy is best.
3. The "evening" of results v2.0 used the factor 1.14 instead of 0.851. It is kept and named an **overload** scenario.

## Consequences

- The delivery task asked for the final runs on v3. This is a deviation, and the final report names it.
- A traffic count at more junctions would settle the question: the demand would no longer need the model that causes
  the flip.
