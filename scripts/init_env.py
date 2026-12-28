#!/usr/bin/env python3
"""Create or complete the local `.env` with random secrets (standard library only).

    python scripts/init_env.py

Copies `.env.example` when there is no `.env`, then fills in the secret keys that are missing or
empty. Values that are already set are never changed. No secret is printed. Works on
macOS, Linux and Windows.
"""

from __future__ import annotations

import argparse
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _token() -> str:
    return secrets.token_urlsafe(24)


def _users() -> str:
    return ";".join(f"{role}:{_token()}:{role}" for role in ("admin", "operator", "viewer"))


def _v2i_keys() -> str:
    vehicles = ("ambulance-sim-01", "firetruck-sim-01")  # simulated transponders
    return ";".join(f"{v}:{secrets.token_hex(32)}" for v in vehicles)


GENERATORS = {
    "JWT_SECRET": lambda: secrets.token_urlsafe(48),
    "AUTH_USERS": _users,
    "V2I_KEYS": _v2i_keys,
    "MQTT_BACKEND_PASSWORD": _token,
    "MQTT_AI_PASSWORD": _token,
    "MQTT_EDGE_PASSWORD": _token,
    "MQTT_V2I_PASSWORD": _token,
    "MQTT_CONTROLLER_PASSWORD": _token,
    "MQTT_SIMULATOR_PASSWORD": _token,
}


def fill(text: str) -> tuple[str, list[str]]:
    """Return the text with every missing or empty secret set, and the names that were set."""
    done = []
    for key, make in GENERATORS.items():
        line = re.compile(rf"^{key}=(.*)$", re.MULTILINE)
        found = line.search(text)
        if found and found.group(1).strip():
            continue
        new = f"{key}={make()}"
        if found:
            text = text[: found.start()] + new + text[found.end() :]
        else:
            text = text.rstrip("\n") + f"\n{new}\n"
        done.append(key)
    return text, done


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--env", type=Path, default=ROOT / ".env")
    ap.add_argument("--example", type=Path, default=ROOT / ".env.example")
    args = ap.parse_args(argv)
    source = args.env if args.env.exists() else args.example
    text, done = fill(source.read_text(encoding="utf-8"))
    if done:
        args.env.touch(mode=0o600)
        args.env.chmod(0o600)  # owner only (no effect on Windows)
        args.env.write_text(text, encoding="utf-8", newline="\n")
    print(f"{args.env}: " + (f"generated {', '.join(done)}" if done else "nothing to do"))
    print("Dashboard logins: see AUTH_USERS in that file.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
