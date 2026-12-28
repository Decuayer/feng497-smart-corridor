# ADR 0005: Simulators use the real interfaces

- **Status:** Proposed (in use; to be reviewed by the team)
- **Date:** 2026-12-11
- **Deciders:** Demir Cücü

## Context

Cameras, radios and ESP32 boards are not ready, but the modules must be integrated and demonstrated.

## Decision

1. SUMO plays the streets. The AI bridge publishes camera and transponder messages with the accounts of those devices, so every message takes the real path.
2. `integration/` holds stand-ins for the ESP32 and the V2I radio. They know only the contracts, not the code of other modules.
3. End-to-end tests use the running stack from outside and are part of CI.

## Alternatives considered

- **Shortcuts inside one process**: faster, but they would not test the broker, the permissions or the signatures.
- **Waiting for the hardware**: integration problems would appear in the last weeks.

## Consequences

- A real device can replace its simulator one by one.
- Passing tests say nothing about electronics: interlock time, radio range and camera accuracy must be measured on hardware.
