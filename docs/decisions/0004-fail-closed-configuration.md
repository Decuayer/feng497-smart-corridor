# ADR 0004: Refuse to start instead of running with weak defaults

- **Status:** Proposed (in use; to be reviewed by the team)
- **Date:** 2026-12-11
- **Deciders:** Demir Cücü

## Context

The first backend had built-in logins, a default token secret and an anonymous broker.

## Decision

1. Without `AUTH_USERS` and a long `JWT_SECRET` the backend does not start. Public demo logins exist only with `DEMO_MODE=true`, which needs no broker.
2. Every broker client has its own account and topic permissions. An account without a password does not exist.
3. `scripts/init_env.py` generates random secrets, so the safe way is also the easy way.
4. Ports are published on `127.0.0.1` unless `BIND_ADDR` is set.

## Alternatives considered

- **Warnings only**: they are overlooked.
- **An identity provider**: too much for a system with a handful of operators.

## Consequences

- One extra setup step for everybody.
- Accounts are per device type, not per device. To be decided with Nihat and Tolga.
