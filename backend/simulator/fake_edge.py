#!/usr/bin/env python3
"""Fake edge devices: publish contract-shaped telemetry to MQTT (dev/demo only).

    python fake_edge.py --host localhost --rate 1.0
    python fake_edge.py --emergency        # also send an ambulance request every 30 s

Messages follow shared/contracts/schemas/queue_telemetry + emergency_request (DRAFT v0.1.0) and
the topic tree in shared/contracts/mqtt_topics.md. Config comes from MQTT_* environment variables
(see the root .env.example); command-line flags override them.
"""

import argparse
import json
import math
import os
import random
import time
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt  # installed with aiomqtt

INTERSECTIONS = ["alsancak_station", "lozan", "montro", "basmane", "cankaya", "konak_pier"]
APPROACHES = ["north", "south", "east", "west"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def queue_message(iid: str, t: float, phase: float) -> dict:
    lanes = []
    for arm in APPROACHES:
        base = 0.5 + 0.4 * math.sin(t / 40 + phase)  # slow wave, 0.1..0.9
        base += 0.15 * (1 if arm in ("north", "south") else -1) * math.sin(t / 15)
        load = min(max(base + random.gauss(0, 0.05), 0.02), 1.0)
        lanes.append(
            {
                "lane_id": f"{iid}_{arm[0]}_1",
                "approach": arm,
                "queue_vehicles": int(load * 20 + random.randint(0, 2)),
                "queue_length_m": round(load * 80, 1),
                "occupancy": round(load, 3),
                "counts": {"car": int(load * 20), "bus": 1 if load > 0.6 else 0},
            }
        )
    return {
        "schema_version": "0.1.0",
        "message_id": str(uuid.uuid4()),
        "timestamp": now_iso(),
        "intersection_id": iid,
        "source_id": f"fake-edge-{iid}",
        "inference_latency_ms": round(random.uniform(55, 95), 1),
        "emergency_vehicle_detected": False,
        "lanes": lanes,
    }


def emergency_message(request_id: str, step: int, cancel: bool = False) -> dict:
    route = INTERSECTIONS[step:]
    return {
        "schema_version": "0.1.0",
        "request_id": request_id,
        "timestamp": now_iso(),
        "vehicle_id": "fake-ambulance-01",
        "vehicle_type": "ambulance",
        "request_type": "cancel" if cancel else ("request" if step == 0 else "update"),
        "priority": 1,
        "source": "simulation",
        "approaching_intersection_id": INTERSECTIONS[min(step, len(INTERSECTIONS) - 1)],
        "route": {"intersection_ids": route},
        "auth": {"verified": True, "method": "simulation"},
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    ap.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    ap.add_argument("--prefix", default=os.getenv("MQTT_TOPIC_PREFIX", "izmir/corridor/v1"))
    ap.add_argument("--rate", type=float, default=1.0, help="messages per intersection per second")
    ap.add_argument("--emergency", action="store_true")
    args = ap.parse_args()
    prefix = args.prefix.strip("/")

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id=f"fake-edge-{random.randint(0, 9999)}"
    )
    if os.getenv("MQTT_USERNAME"):
        client.username_pw_set(os.getenv("MQTT_USERNAME"), os.getenv("MQTT_PASSWORD") or None)
    if os.getenv("MQTT_USE_TLS", "false").lower() == "true":
        client.tls_set(ca_certs=os.getenv("MQTT_CA_FILE") or None)
    # One Last Will per connection is the MQTT limit: demo it on the first intersection.
    client.will_set(f"{prefix}/edge/{INTERSECTIONS[0]}/status", "offline", qos=1, retain=True)

    def on_connect(_client, _userdata, _flags, reason, _props) -> None:
        if reason.is_failure:  # e.g. wrong MQTT_USERNAME / MQTT_PASSWORD
            print(f"broker refused the connection: {reason}", flush=True)

    client.on_connect = on_connect
    client.connect(args.host, args.port)
    client.loop_start()

    for iid in INTERSECTIONS:
        client.publish(f"{prefix}/edge/{iid}/status", "online", qos=1, retain=True)

    phases = {iid: random.uniform(0, 6.28) for iid in INTERSECTIONS}
    t0 = time.time()
    amb_start = None
    last_amb = 0.0
    request_id = str(uuid.uuid4())
    print(f"publishing to {args.host}:{args.port} under {prefix}, Ctrl+C to stop")
    try:
        while True:
            t = time.time() - t0
            for iid in INTERSECTIONS:
                msg = queue_message(iid, t, phases[iid])
                client.publish(f"{prefix}/edge/{iid}/queue", json.dumps(msg), qos=0)
            if args.emergency:
                if amb_start is None and time.time() - last_amb > 30:
                    amb_start, request_id = time.time(), str(uuid.uuid4())
                if amb_start is not None:
                    step = int((time.time() - amb_start) / 6)
                    done = step >= len(INTERSECTIONS)
                    msg = emergency_message(request_id, step, cancel=done)
                    client.publish(f"{prefix}/emergency/request", json.dumps(msg), qos=1)
                    if done:
                        amb_start, last_amb = None, time.time()
            time.sleep(1.0 / args.rate)
    except KeyboardInterrupt:
        pass
    finally:
        for iid in INTERSECTIONS:
            client.publish(f"{prefix}/edge/{iid}/status", "offline", qos=1, retain=True)
        time.sleep(0.3)
        client.loop_stop()
        client.disconnect()


if __name__ == "__main__":
    main()
