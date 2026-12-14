# dashboard/: Web operator dashboard

- **Owner:** Ario Bashiri (CE)
- **Status:** in progress (login, live map, queue charts, KPI panels, emergency tracking, signal states, event log, operator briefing, BPR route balancing). Not yet done: forecasts.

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

### WebSocket

The page opens **one** WebSocket ([`src/lib/socket.ts`](src/lib/socket.ts)): one ticket from `POST /auth/ws-ticket` per (re)connect and one reconnect loop (2 s). `useTrafficStream` and `useCameraStream` subscribe to it and get only their message types; each reloads its REST state after a reconnect. Both keep the latest data in refs and render once per second.

### Live cameras (DRAFT, observability only)

Section "Live cameras (observability only)", fed by `useCameraStream` (`GET /cameras`, the `camera`, `camera_health` and `camera_batch` events, `GET /cameras/{id}/history`). Pure logic and labels are in [`src/lib/cameras.ts`](src/lib/cameras.ts); types come from the generated `contracts.ts`. The camera numbers are never used for control and never feed the KPI tiles.

- **Live cameras card:** state (text and colour), fps, availability, last-seen age, own or proxy camera of a light, and a provenance badge that is always visible: `LIVE · IZUM camera` or `SYNTHETIC`. Lane table (lane_map id, approach, description, vehicles, stopped, queue), class mix, 10-minute queue chart per lane. "≈ estimate" appears once, in the queue header and the footnote, while the camera has no homography (queue = stopped vehicles × 7.5 m).
- **Null is not zero:** a class the model cannot detect shows "n/a – not detectable" with a tooltip, never 0.
- **Current or last known:** values count as current only while the camera is ONLINE or DEGRADED and not stale (no observation for `CAMERA_STALE_AFTER_S`). Otherwise fps shows "—", availability is hidden, and the table, class mix and chart say "Last known values at <time> · <age> old" in muted text, with grey lines told apart by their dash pattern (also in the legend). Old values are never shown as current.
- **Live camera vs simulation:** for the selected camera's light, one row per approach (camera lanes grouped by their lane_map approach, with the ids listed): the camera's longest lane queue and total stopped / vehicles next to the simulation's approach queue. Two labelled columns, never merged or averaged. While the camera is not current, its column says "last known · <age> old" in muted text, with a notice that it is not comparable with the current simulation.
- **Map:** a camera icon beside its true position (dot and leader line), coloured by health; the state is also in its tooltip and title. Filled glyph = stream, outlined = snapshot camera, dashed outline and hollow dot = not mapped to a light. Below zoom 15 nearby cameras become a numbered badge with the worst health of its members (grid clustering in [`src/lib/fleet.ts`](src/lib/fleet.ts), no extra library); a click zooms in. The tooltip has the mode, refresh interval, last seen and mapping. "Show all cameras" fits the map to the fleet. A click selects the camera and its light.
- **Camera fleet table** ([`CameraFleet.tsx`](src/components/CameraFleet.tsx)): every camera with health, refresh, vehicles, availability, last seen, mapping and priority; filters (health, mode, mapping, lanes, search), sorting (unknown values last), 15 rows per page. Selecting a row opens the camera card and, for a camera mapped to a pilot, the live-vs-simulation panel. The card's own picker is shown only up to 6 cameras.
- **Snapshot cameras:** refreshed every few minutes; STALE only after the backend's per-camera `stale_after_s`. Cameras without lanes show whole-picture counts. `stopped` and `queue` that could not be estimated show "n/a", never 0.
- **Pilot candidates (proposal):** a checkbox on the map card shows the extension boxes and the best candidates of both lists from [`public/pilot_candidates.geojson`](public/pilot_candidates.geojson), a copy of `edge/reports/pilot_candidates/candidates.geojson` written by `edge/scripts/pilot_candidates.py` (do not edit; © OpenStreetMap contributors, ODbL).
- **States:** loading, error, "no cameras", disconnected. No images, video or stream links anywhere.
- **Contrast:** `tests/contrast.test.ts` reads the colours from `globals.css` and checks the camera texts and badges (fleet table and cluster badges included) against WCAG AA (4.5:1) in light and dark mode, and the map marker colours against 3:1 on the map.
