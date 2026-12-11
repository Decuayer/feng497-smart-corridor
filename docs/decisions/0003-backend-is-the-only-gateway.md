# ADR 0003: The backend is the only way to the controllers

- **Status:** Proposed (in use; to be reviewed by the team)
- **Date:** 2026-12-11
- **Deciders:** Demir Cücü

## Context

A learned policy can output anything, and an emergency request can be forged. A wrong command must not reach a signal head.

## Decision

1. The AI publishes requests to `ai/...`. Only the backend may write to `control/...`; the broker's ACL enforces it.
2. The gateway checks schema, phase plan, sequence, minimum and maximum green, and that a preemption belongs to a verified emergency.
3. Emergency frames are signed per vehicle (HMAC-SHA256) with a time window and a counter. Only the backend holds the keys.
4. The controller checks the limits again, and the hardware interlock and watchdog stay authoritative.

## Alternatives considered

- **AI publishes directly to the controllers**: one hop less, but then the AI's own checks are the only ones.
- **Verification in the V2I gateway**: keys would have to live on devices at the roadside.

## Consequences

- If the backend is down, no commands arrive. Controllers then run locally, and the AI releases emergency greens.
- Every decision is logged with the reason.
