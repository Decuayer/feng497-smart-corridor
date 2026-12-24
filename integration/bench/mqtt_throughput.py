#!/usr/bin/env python3
"""Broker throughput against the proposal's limit (scope 5: at least 500 messages per second).

    docker run --rm -d --name corridor-bench-mqtt -p 127.0.0.1:1893:1883 \\
        eclipse-mosquitto:2 mosquitto -c /mosquitto-no-auth.conf
    python integration/bench/mqtt_throughput.py --port 1893 \\
        --out integration/bench/mqtt_throughput.json
    docker stop corridor-bench-mqtt

Sends camera_observation examples (shared/contracts) at a fixed rate with QoS 1 and measures what
one subscriber receives. Use a broker of its own, never the demo's. Measures the broker on this
computer without logins and access rules, not a field network and not the backend.
"""

from __future__ import annotations

import argparse
import json
import platform
import struct
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = ROOT / "shared/contracts/schemas/v0.2/examples/camera_observation.example.json"
TOPIC = "bench/throughput"
TARGET = 500


def client(name: str, args: argparse.Namespace) -> mqtt.Client:
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name)
    c.max_queued_messages_set(0)
    c.max_inflight_messages_set(200)
    c.connect(args.host, args.port)
    c.loop_start()
    return c


def percentile(values: list[float], q: float) -> float:
    return sorted(values)[min(len(values) - 1, int(q * len(values)))]


def run(rate: int, seconds: float, args: argparse.Namespace) -> dict:
    body = json.dumps(json.loads(EXAMPLE.read_text("utf-8")), separators=(",", ":")).encode()
    delays: list[float] = []
    arrived: list[float] = []
    ready = threading.Event()

    def on_message(_c, _u, msg) -> None:
        now = time.perf_counter()
        delays.append((now - struct.unpack("d", msg.payload[:8])[0]) * 1000)
        arrived.append(now)

    sub, pub = client(f"bench-sub-{rate}", args), client(f"bench-pub-{rate}", args)
    sub.on_message = on_message
    sub.on_subscribe = lambda *_: ready.set()
    sub.subscribe(TOPIC, qos=1)
    if not ready.wait(5):
        raise SystemExit("no answer to the subscription")
    total, start = int(rate * seconds), time.perf_counter()
    for i in range(total):
        wait = start + i / rate - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
        pub.publish(TOPIC, struct.pack("d", time.perf_counter()) + body, qos=1)
    sent_s = time.perf_counter() - start
    deadline = time.time() + 15
    while len(arrived) < total and time.time() < deadline:
        time.sleep(0.05)
    for c in (pub, sub):
        c.disconnect()
        c.loop_stop()
    span = arrived[-1] - arrived[0] if len(arrived) > 1 else 0.0
    return {
        "asked_per_s": rate,
        "sent_per_s": round(total / sent_s, 1),
        "received_per_s": round((len(arrived) - 1) / span, 1) if span else 0.0,
        "sent": total,
        "received": len(arrived),
        "lost": total - len(arrived),
        "delay_ms_median": round(percentile(delays, 0.5), 2) if delays else None,
        "delay_ms_p95": round(percentile(delays, 0.95), 2) if delays else None,
        "message_bytes": len(body) + 8,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, required=True, help="a broker only for this test")
    ap.add_argument("--rates", type=int, nargs="+", default=[500, 1000, 2000])
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    rows = []
    for rate in args.rates:
        rows.append(run(rate, args.seconds, args))
        print(rows[-1], flush=True)
    ok = [r for r in rows if r["received"] == r["sent"] and r["received_per_s"] >= TARGET * 0.99]
    report = {
        "measured_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "what": "eclipse-mosquitto:2 in Docker on the development computer, QoS 1, "
        "1 publisher, 1 subscriber, no logins",
        "machine": f"{platform.system()} {platform.machine()}",
        "target_per_s": TARGET,
        "met": bool(ok),
        "rows": rows,
    }
    if args.out:
        args.out.write_text(json.dumps(report, indent=2) + "\n", "utf-8")


if __name__ == "__main__":
    main()
