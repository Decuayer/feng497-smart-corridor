#!/usr/bin/env python3
"""Fake edge devices: publish contract-shaped telemetry to MQTT (dev/demo only).

    python fake_edge.py --host localhost --rate 1.0
    python fake_edge.py --emergency        # also send an ambulance request every 30 s
    python fake_edge.py --lights all       # all 24 lights instead of the six pilots

Messages follow shared/contracts v0.2 (DRAFT): envelope + queue_telemetry, device_status and
emergency_request. Like real devices, every intersection has its own connection and last will.
Config comes from MQTT_* environment variables (see the root .env.example); command-line flags
override them.
"""

import argparse
import json
import math
import os
import random
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt  # installed with aiomqtt

# Next to this folder in the repo, in the working directory in the Docker image.
_REGISTRY = Path("app/contracts/registry.json")
_PATHS = (Path(__file__).resolve().parents[1] / _REGISTRY, _REGISTRY)
LIGHTS = {
    light["id"]: light
    for light in json.loads(next(p for p in _PATHS if p.exists()).read_text("utf-8"))[
        "intersections"
    ]
}
INTERSECTIONS = [i for i, light in LIGHTS.items() if light["class"] == "pilot"]
HEARTBEAT_S = 10.0


def envelope(type_: str, payload: dict, source: str, correlation_id: str | None = None) -> dict:
    message_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    return {
        "message_id": message_id,
        "schema_version": "0.2.0",
        "type": type_,
        "source": source,
        "timestamp": now.replace("+00:00", "Z"),
        "correlation_id": correlation_id or message_id,
        "synthetic": True,
        "payload": payload,
    }


def queue_message(iid: str, t: float, phase: float) -> dict:
    lanes = []
    for lane_id, approach in LIGHTS[iid]["lanes"].items():
        base = 0.5 + 0.4 * math.sin(t / 40 + phase)  # slow wave, 0.1..0.9
        base += 0.15 * (1 if approach.startswith(("north", "south")) else -1) * math.sin(t / 15)
        load = min(max(base + random.gauss(0, 0.05), 0.02), 1.0)
        lanes.append(
            {
                "lane_id": lane_id,
                "approach": approach,
                "queue_vehicles": int(load * 20 + random.randint(0, 2)),
                "queue_length_m": round(load * 80, 1),
                "occupancy": round(load, 3),
                "counts": {"car": int(load * 20), "bus": 1 if load > 0.6 else 0},
            }
        )
    body = {
        "intersection_id": iid,
        "inference_latency_ms": round(random.uniform(55, 95), 1),
        "emergency_vehicle_detected": False,
        "lanes": lanes,
    }
    return envelope("queue_telemetry", body, f"edge-{iid}")


def status_message(iid: str, status: str, reason: str) -> dict:
    device = f"edge-{iid}"
    body = {"device_id": device, "intersection_id": iid, "status": status, "reason": reason}
    return envelope("device_status", body, device)


def emergency_message(request_id: str, step: int, cancel: bool = False) -> dict:
    here = INTERSECTIONS[min(step, len(INTERSECTIONS) - 1)]
    body = {
        "request_id": request_id,
        "vehicle_id": "fake-ambulance-01",
        "vehicle_type": "ambulance",
        "request_type": "cancel" if cancel else ("request" if step == 0 else "update"),
        "priority": 1,
        "channel": "simulation",
        "position": LIGHTS[here]["location"],
        "approaching_intersection_id": here,
        "route_intersection_ids": INTERSECTIONS[step:],
        # TEMPORARY: only the backend may claim this once it verifies raw V2I frames itself.
        "auth": {"verified": True, "method": "operator", "verified_by": "fake-edge"},
    }
    return envelope("emergency_request", body, "fake-edge", correlation_id=request_id)


class Device:
    """One edge device: its own MQTT connection, last will and heartbeat."""

    def __init__(self, iid: str, args: argparse.Namespace) -> None:
        self.iid, self.prefix = iid, args.prefix.strip("/")
        self.status_topic = f"{self.prefix}/edge/{iid}/status"
        c = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=f"edge-{iid}-{uuid.uuid4().hex[:6]}"
        )
        if os.getenv("MQTT_USERNAME"):
            c.username_pw_set(os.getenv("MQTT_USERNAME"), os.getenv("MQTT_PASSWORD") or None)
        if os.getenv("MQTT_USE_TLS", "false").lower() == "true":
            c.tls_set(ca_certs=os.getenv("MQTT_CA_FILE") or None)
        will = json.dumps(status_message(iid, "offline", "last_will"))
        c.will_set(self.status_topic, will, qos=1, retain=True)
        c.on_connect = self._on_connect
        c.connect(args.host, args.port)
        c.loop_start()
        self.client = c
        self.phase = random.uniform(0, 6.28)

    def _on_connect(self, _client, _userdata, _flags, reason, _props) -> None:
        if reason.is_failure:  # e.g. wrong MQTT_USERNAME / MQTT_PASSWORD
            print(f"broker refused the connection: {reason}", flush=True)
        else:
            self.status("online", "startup")

    def status(self, status: str, reason: str) -> None:
        msg = json.dumps(status_message(self.iid, status, reason))
        self.client.publish(self.status_topic, msg, qos=1, retain=True)

    def telemetry(self, t: float) -> None:
        msg = json.dumps(queue_message(self.iid, t, self.phase))
        self.client.publish(f"{self.prefix}/edge/{self.iid}/queue", msg, qos=0)

    def stop(self) -> None:
        self.status("offline", "shutdown")
        time.sleep(0.05)
        self.client.disconnect()
        self.client.loop_stop()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.getenv("MQTT_HOST", "localhost"))
    ap.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    ap.add_argument("--prefix", default=os.getenv("MQTT_TOPIC_PREFIX", "izmir/corridor/v1"))
    ap.add_argument("--rate", type=float, default=1.0, help="messages per intersection per second")
    ap.add_argument("--lights", choices=("pilot", "all"), default="pilot")
    ap.add_argument("--emergency", action="store_true")
    args = ap.parse_args()

    devices = [Device(i, args) for i in (INTERSECTIONS if args.lights == "pilot" else LIGHTS)]
    t0 = last_beat = time.time()
    amb_start = None
    last_amb = 0.0
    request_id = str(uuid.uuid4())
    print(f"publishing to {args.host}:{args.port} under {args.prefix}, Ctrl+C to stop")
    try:
        while True:
            now = time.time()
            for d in devices:
                d.telemetry(now - t0)
                if now - last_beat >= HEARTBEAT_S:
                    d.status("online", "heartbeat")
            if now - last_beat >= HEARTBEAT_S:
                last_beat = now
            if args.emergency:
                if amb_start is None and now - last_amb > 30:
                    amb_start, request_id = now, str(uuid.uuid4())
                if amb_start is not None:
                    step = int((now - amb_start) / 6)
                    done = step >= len(INTERSECTIONS)
                    msg = emergency_message(request_id, step, cancel=done)
                    topic = f"{args.prefix.strip('/')}/emergency/request"
                    devices[0].client.publish(topic, json.dumps(msg), qos=1)
                    if done:
                        amb_start, last_amb = None, now
            time.sleep(1.0 / args.rate)
    except KeyboardInterrupt:
        pass
    finally:
        for d in devices:
            d.stop()


if __name__ == "__main__":
    main()
