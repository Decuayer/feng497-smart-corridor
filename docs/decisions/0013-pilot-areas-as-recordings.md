# ADR 0013: More pilot areas are configuration, and the demo shows them as recordings

- **Status:** Proposed
- **Date:** 2026-12-24
- **Deciders:** Demir Cücü (project manager); reviewers: Öykü (networks), Ario (dashboard, app)

## Context

The system should be shown outside the core corridor too. The live bridge, the contracts and the
hardware simulators know six intersections. No traffic count is published inside the new areas.

## Decision

1. **An area is a folder with a configuration file.** `python -m corridor_twin --twin izmir_<area> build` makes its
   network, plans and demand ([guide](../adding_a_pilot_area.md)). No code per area.
2. **Areas live in their own section** `areas` of `intersections.yaml` (DRAFT). The six pilot ids, the MQTT topics and
   the hardware are unchanged.
3. **The dashboard and the app show recorded runs**, with a banner that says so. The live bridge runs the core network
   only. ASSUMPTION: one live network is enough for the demo; a second bridge would double the load on the laptop.
4. **Traffic in an area without counts is assumed**, and every view of its results says that. Such an area shows
   how the method transfers. It gives no benefit figure for İzmir.
5. **Losses are shown.** In Konak south-west no strategy beats today's assumed plans on the held-out seeds, and the
   area stays in the selector with that result.

## Consequences

- Results of all areas come from one file, `shared/contracts/registry/area_results.json`, written from the run
  rows by `corridor_ai.reporting.areas`.
- An area can go live later by starting a bridge with its network. Its lights then need contract ids that the
  hardware and the gateway know.
