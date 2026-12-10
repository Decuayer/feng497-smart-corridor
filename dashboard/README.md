# dashboard/: Web operator dashboard

- **Owner:** Ario Bashiri (CE)
- **Status:** in progress (login, live map, queue charts, KPI panels, emergency tracking, signal states, event log, BPR route balancing). Not yet done: LLM briefing panel, forecasts.

## Purpose

A React or Next.js web application for traffic operators. It shows live lane queues, signal phases, emergency vehicle tracking, CO₂ KPIs, forecasts and the LLM briefings and alerts.

## Scope

**Belongs here:** the frontend application, its components, state management, map views, charts, the WebSocket/REST client, and eslint + prettier configuration.

**Does not belong here:** backend services and data storage (`backend/`), model logic (`ai/`), the mobile app (owner TBD).

## Planned sub-structure

```
dashboard/
├── package.json, eslint and prettier config
├── src/        # pages/app, components, hooks, api client
├── public/
└── tests/
```

## Interfaces

- **Consumes:** the backend REST/WebSocket API (to be defined by Ario), which carries data in the formats of [`shared/contracts/schemas/`](../shared/contracts/schemas/).
- **Produces:** operator actions, if any (e.g. manual overrides). These must go through the backend and respect the signal safety limits.

## Setup, run, test

Built with Next.js 16 and React 19. Requires Node.js 22.12 or newer (LTS) and a running backend (see [`backend/README.md`](../backend/README.md)).

```bash
cd dashboard
npm install            # CI uses `npm ci`; keep package-lock.json committed
npm run dev            # http://localhost:3000, expects the API on NEXT_PUBLIC_API_URL
npm run lint           # eslint (next/core-web-vitals + prettier)
npm run typecheck
npm test               # vitest
npm run build
```

`NEXT_PUBLIC_API_URL` (default `http://localhost:8000`) is documented in the root [`.env.example`](../.env.example). Next.js reads `.env.local` in this folder, which is gitignored. Log in with a user from the backend's `AUTH_USERS`; in demo mode without `AUTH_USERS` the backend uses public demo users.

Names, positions and classes of the 24 lights come from the backend (`/registry`, generated from [`intersections.yaml`](../shared/contracts/intersections.yaml)). KPIs count the six pilots; lights without a camera are small grey dots on the map. `src/lib/contracts.ts` is generated, do not edit it.
