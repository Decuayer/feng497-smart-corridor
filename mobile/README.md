# mobile/: Operator app (Flutter)

- **Owner:** TBD (proposed: Ario Bashiri). This folder is new: add a row to the ownership tables in `CLAUDE.md` and `CODEOWNERS` when the team agrees.
- **Status:** in progress (sign-in, live queues, map, alerts, route balancing). Not yet done: crowd-sourced GPS telemetry, push notifications, operator controls (`POST /ai/control`).

## What it does

A phone version of the web dashboard, talking to the same backend (`/api/v1`, see [`backend/README.md`](../backend/README.md)).

| Tab | Shows | Backend |
|---|---|---|
| Live | KPI tiles (online lights, average queue, emergencies, messages) and one card per intersection with its approach queues; tap for the chart per approach (queue or occupancy) and the signal state | `/metrics`, `/intersections`, `/intersections/{id}/history`, WebSocket `telemetry`, `signal` |
| Map | OpenStreetMap, pilots coloured by queue, other lights grey, emergency vehicles with their route | `/registry`, `/emergencies`, WebSocket `emergency` |
| Alerts | Active emergency vehicles, the AI operator briefing, recent warning events | `/emergencies`, `/briefings`, `/logs`, WebSocket `briefing`, `log` |
| Routes | The BPR link table and a two-route comparison with a balanced split of the demand (operator or admin role) | `/links`, `POST /route/recommend` |

The first picture comes from REST, then one WebSocket keeps it live (one-time ticket from `POST /auth/ws-ticket`, reconnect every 2 s, reload after a reconnect). Screens refresh at most once per second, like the dashboard.

## Sign-in

1. The user signs in with **Firebase** (email + password; accounts can also be created in the app).
2. The app sends the Firebase ID token to `POST /api/v1/auth/firebase`. The backend checks it and returns its normal token, so roles (`viewer`, `operator`, `admin`), WebSocket tickets and logout work as for the web dashboard.
3. The backend only accepts **verified emails that are on its allowlist** (`FIREBASE_USERS`). A stranger who signs up in your Firebase project gets nothing. Because of this the app asks new accounts to confirm their email before it connects.

If the backend answers 401, the app silently exchanges a fresh Firebase token once and retries.

## Setup

Requires the Flutter SDK (stable, Dart 3.4 or newer).

### 1. Create the platform folders (once)

The repo keeps only the Dart code. Generate `android/` and `ios/` next to it:

```bash
cd mobile
flutter create . --org tr.edu.izmir.corridor --project-name izmir_corridor_mobile --platforms=android,ios
flutter pub get
```

(`flutter create .` keeps the existing `lib/`, `test/` and `pubspec.yaml`. Check with `git diff` that it did not overwrite them.)

For development over plain `http://` (the backend has no TLS yet):

- **Android:** in `android/app/src/main/AndroidManifest.xml` add `<uses-permission android:name="android.permission.INTERNET"/>` above `<application ...>` (only the debug manifest has it by default) and `android:usesCleartextTraffic="true"` inside `<application ...>`.
- **iOS:** add an App Transport Security exception for your server in `ios/Runner/Info.plist`, or use https.

Remove the cleartext setting before any release build and put the backend behind TLS.

### 2. Firebase project

1. Firebase console, create a project, then Authentication, Sign-in method: enable **Email/Password**. Under Settings, User actions you can switch off self sign-up and create the accounts yourself.
2. Project settings, Your apps: add an Android and/or iOS app and note `apiKey`, `appId`, `messagingSenderId` and the project id. You do **not** need `google-services.json` or `flutterfire configure`: the app builds its Firebase options from `--dart-define` values.
3. Give the project id and the allowed people to the backend (root `.env`, keys are in [`.env.example`](../.env.example)):

```
FIREBASE_PROJECT_ID=your-project-id
FIREBASE_USERS=ario@example.com:admin;operator@example.com:operator;guest@example.com:viewer
```

Restart the backend (`docker compose --env-file ../.env up --build` in `backend/`).

### 3. Run

```bash
flutter run \
  --dart-define=API_URL=http://10.0.2.2:8000 \
  --dart-define=FIREBASE_API_KEY=... \
  --dart-define=FIREBASE_APP_ID=... \
  --dart-define=FIREBASE_MESSAGING_SENDER_ID=... \
  --dart-define=FIREBASE_PROJECT_ID=...
```

`10.0.2.2` is the PC as seen from the Android emulator. On a real phone use the PC's LAN address (`http://192.168.x.x:8000`), on the same Wi-Fi; the URL can also be changed in the app (login screen, "Server"). The backend's Docker ports are bound to `127.0.0.1` by default: set `BIND_ADDR` (see `backend/README.md`) for phone tests, on a trusted network only. Without the Firebase values the app shows a setup screen instead of crashing.

For a quick look without Firebase, use the web dashboard (`dashboard/`): this app always signs in with Firebase.

### Tests

```bash
flutter test      # parsing, WebSocket message handling, BPR formula, URLs
flutter analyze
```

The test data are real JSON samples from the backend in demo mode.

## Layout

```
mobile/
├── pubspec.yaml, analysis_options.yaml
├── lib/
│   ├── main.dart            # Firebase init, sign-in gate
│   ├── config.dart          # --dart-define settings
│   ├── models.dart          # JSON classes for /api/v1
│   ├── api_client.dart      # REST + ticket + 401 refresh
│   ├── auth_service.dart    # Firebase Authentication
│   ├── app_state.dart       # data, WebSocket, batching
│   └── screens/             # login, live, intersection, map, alerts, routes
└── test/
```

## Known limits

- Never built or run on a device by the author of this code: the sandbox had no Flutter SDK. The Dart files pass a syntax parser and the backend side is tested (`backend/tests/test_firebase_auth.py`), but run `flutter analyze` and `flutter test` first and expect small fixes.
- Map tiles come from the public OpenStreetMap server (fine for development; use a tile provider for production).
- Only email/password sign-in; no push notifications; state is in memory.
