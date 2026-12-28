# ADR 0002: One envelope, generated models and a light registry

- **Status:** Proposed (in use; to be reviewed by the team)
- **Date:** 2026-12-11
- **Deciders:** Demir Cücü

## Context

The v0.1 messages had different names for the same thing, simulation time in `timestamp`, and no way to follow one emergency across modules. Only six lights had an id, but the SUMO network has 24.

## Decision

1. Every MQTT message is an envelope (`message_id`, `type`, `timestamp`, `correlation_id`, ...) with a typed `payload`.
2. The JSON Schemas are the source of truth. Pydantic models and TypeScript types are generated; CI fails if they are out of date.
3. `intersections.yaml` lists all 24 lights. `class` says why a light matters, `actuation` whether it has a controller. Phase ids (`P1`...) and camera lanes come from generated registries.

## Alternatives considered

- **Protobuf or Avro**: smaller messages, but harder to read and debug on a student project's scale.
- **Hand-written models per module**: this is how the v0.1 mismatches started.

## Consequences

- A contract change is visible in one diff across the modules.
- v0.1 stays valid for the AI's offline files, so two versions exist side by side.
