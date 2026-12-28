# mobile/: Operator app (Flutter)

- **Owner:** Ario Bashiri.
- **Status:** working against `make demo`; built and tested by CI (job "Mobile app"), driven on the iOS simulator. Not done: push notifications, crowd-sourced GPS telemetry, a signed release build.

A phone version of the web dashboard on the same backend (`/api/v1`, see [`backend/README.md`](../backend/README.md)). Every screen carries a badge that says where its numbers come from: **SIMULATION** (the SUMO twin), **SYNTHETIC** (generated test data) or **LIVE CAMERA**. The app never talks to a real traffic light.

| Tab | Shows | Backend |
|---|---|---|
| Live | Active strategy and scenario, network KPIs, one card per pilot intersection; tap for the queue or occupancy chart and the signal phase; the camera list | `/ai/runtime`, `/ai/metrics`, `/metrics`, `/intersections`, `/signals`, `/cameras` |
| Map | OpenStreetMap, pilots coloured by queue, emergency vehicles with their route, a green ring on lights that are being pre-cleared | `/registry`, `/emergencies` |
| Control | Green wave with the arrival time per light; for operators and admins "Send ambulance" and the strategy switch, each after a confirmation | `POST /ai/control` (audited, simulation only) |
| Alerts | Emergency vehicles, the operator briefing, recent events: repeats in one row, filter by kind | `/emergencies`, `/briefings`, `/logs` |
| Routes | The backend's small **example network** and a two-route comparison (BPR) | `/links`, `POST /route/recommend` |

The menu has the settings: Turkish or English, light or dark, and presentation mode (hides the outages of synthetic cameras; the number of hidden messages stays visible).

The first picture comes from REST, then one WebSocket keeps it live. When the connection is lost, every screen says so with the time of the last data, and the app reconnects by itself.

## Run it without Firebase (demo)

Needs Flutter 3.47.0 (the version CI pins).

```bash
make demo                                  # repository root
cd mobile
cp dart_defines.example.json dart_defines.local.json   # gitignored
```

In `dart_defines.local.json` set `"SIGN_IN": "backend"` and `API_URL`:

| Where the app runs | `API_URL` |
|---|---|
| Android emulator | `http://10.0.2.2:8000` |
| iOS simulator | `http://localhost:8000` |
| Phone on the same Wi-Fi | `http://<address of the PC>:8000`, and set `BIND_ADDR` (see `backend/README.md`), on a trusted network only |

```bash
flutter run --dart-define-from-file=dart_defines.local.json
```

Sign in with a user of `AUTH_USERS` in the root `.env`. The address can also be changed on the sign-in screen ("Server").

CI uploads a debug APK built this way (artifact `smart-corridor-debug-apk`).

## Run it with Firebase (default)

1. Firebase console: create a project and enable **Email/Password** under Authentication.
2. Project settings, Your apps: add an Android and/or iOS app with the id `tr.edu.izmir.corridor.smartcorridor`. Copy `apiKey`, `appId`, `messagingSenderId` and the project id into `dart_defines.local.json`. `google-services.json` and `flutterfire configure` are not needed.
3. Give the project id and the allowed people to the backend in the root `.env` (`FIREBASE_PROJECT_ID`, `FIREBASE_USERS`, explained in [`.env.example`](../.env.example)) and restart it.

The app exchanges the Firebase ID token at `POST /auth/firebase` for the normal backend token, so roles and logout work as on the web. The backend accepts only **verified e-mail addresses on its allowlist**: a stranger who signs up gets nothing. Without Firebase values the app shows a setup screen.

Never commit `dart_defines.local.json` or any Firebase value: the repository is public.

## Plain http

Debug and profile builds may use `http://`. A **release** build accepts only `https://` (checked in `lib/config.dart`, because Dart sockets do not follow the Android and iOS rules).

## Tests

```bash
dart format --output=none --set-exit-if-changed lib test integration_test test_driver
flutter analyze
flutter test
```

`flutter test` needs no server: parsing, WebSocket messages, provenance, green wave, every tab at 320 and 412 px with text scale 1.0, 1.3 and 2.0, roles, confirmations, and that every text has a Turkish translation.

`integration_test/demo_tour_test.dart` drives every screen on a device or simulator against `make demo` and saves screenshots; its header has the command and the settings it needs. `scripts/record_walkthrough.py` records the app next to the dashboard.

## Known limits

- Android is proven by the build in CI, not on a device: no Android emulator was available.
- The Firebase sign-in is covered by backend tests with generated keys, not against a real Firebase project in CI.
- iOS: Swift Package Manager cannot resolve the Firebase plugins when the path of the checkout contains a **space**. Build from a path without one.
- Map tiles come from the public OpenStreetMap server: fine for a demo, not for production. Without internet the lights are drawn on an empty map.
- Texts written by the backend (events, briefing) are in English in both languages.

App icons and launch images are drawn by `tool/make_icons.py`.
