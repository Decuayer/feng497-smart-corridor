# ADR 0009: Runtime control of the AI and its simulation via `ai/control`

- **Status:** Proposed (backend part in use; ai-bridge part in progress)
- **Date:** 2026-12-18
- **Deciders:** Demir Cücü (project manager); backend changes authorised by him in Ario's module

## Decision

1. Admins and operators send runtime commands with `POST /api/v1/ai/control`:
   - `set_controller` (fixed_time | webster | dqn | ippo);
   - `set_scenario`;
   - `set_speed` (1–8);
   - `dispatch_emergency`;
   - `reset`.
2. The backend validates each command (DRAFT `ai_control` schema), writes an `operator_command`
   audit event, rate-limits it per user (`AI_CONTROL_PER_MIN`) and publishes it on `ai/control`.
   Only the backend may write that topic (ACL); only the ai account reads it.
3. The ai-bridge answers in `device_status.runtime` on `ai/status`: controller, pending
   controller, scenario, demand source, speed and the result of the last command. The backend
   shows this as `ai_runtime` (WebSocket snapshot and event, `GET /ai/runtime`) and audits the
   result.
4. Commands act on the **simulation** only. A controller switch takes effect at a phase boundary,
   and every phase still passes the PhaseMachine (min green 10 s, max green 60 s, yellow 3 s,
   all-red 1 s) and the backend's command gateway. A missing or invalid checkpoint falls back to
   Webster with an event. Nothing in `ai/control` reaches `control/...`.
5. An emergency dispatched from the API is an "operator-dispatched (simulation)" vehicle. Its
   preemption still follows the signed V2I path of the simulated transponder.
