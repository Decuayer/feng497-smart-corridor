# Final QA, 24 December 2026

All runs on the presenter's Mac against the branch `feat/integration-final-qa`. Simulation only.

## Tests

| Suite | Result |
|---|---|
| `ai` unit | 347 passed |
| `ai` SUMO | 56 passed |
| `simulation` unit | 96 passed |
| `simulation` SUMO | 19 passed, 1 skipped; the skipped twin build check passes with `TWIN_BUILD_CHECK=1` |
| `backend` | 280 passed |
| `edge` | 270 passed, 2 skipped (needs onnxruntime; needs live camera access) |
| `integration` unit and end to end, against the running demo | 74 passed, twice in a row |
| `dashboard` | 200 passed; types, lint and format clean |
| `mobile` | 41 passed; analysis clean |

The end-to-end tests expect a freshly started demo. Run straight after a click-through that left a lane
closed at speed ×4, two of them (incident, camera outage) failed; after a restart they passed.

**Found here:** when unit and end-to-end tests ran in one command, the end-to-end tests signed their V2I
frames with the made-up keys of the unit tests. The backend refused all of them, so the replay test
failed and the other four attack tests passed for the wrong reason. They now use the keys of the stack,
and the backend's log shows each attack refused for its own reason.

## Demo

| Check | Result |
|---|---|
| Soak, `scripts/soak.py --minutes 60` | 60.5 min, 73 commands, all applied; no restart, no page error, memory steady (AI bridge 256 to 258 MB) |
| Fresh clone from GitHub, `make demo` | ready after 119 s (Docker's build cache was warm; an empty computer takes longer) |
| `make demo-check` | everything ok |
| Every dashboard step of `presentation/demo_script_tr.md`, clicked by a script | 14 of 14 ok |
| The same with Wi-Fi off, images already built | ready after 14 s, 14 of 14 ok |
| Dashboard, 8 tabs, 1440 and 1280 px, light and dark | no overflow, no console error |
| Mobile, 11 screens on two iPhone sizes, light and dark | looked at, fine |

The phone steps were checked in the iOS simulator, not on a real phone.

## Secrets

gitleaks over 322 commits: one finding, a test key made of the bytes 0 to 31 (`backend/tests/test_api.py`).
No e-mail address, stream address, weight file or camera picture is tracked.
