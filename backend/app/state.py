import time
from collections import OrderedDict, defaultdict, deque
from uuid import UUID

from . import config
from .messages import Message
from .models import EmergencyEvent, Link
from .normalize import readings_from_queue
from .registry import PILOTS


class TrafficState:
    """In-memory latest state + ring buffers. Swap for TimescaleDB later if needed."""

    def __init__(self) -> None:
        self.latest: dict[str, dict[str, dict]] = defaultdict(dict)  # iid -> approach -> reading
        self.history: dict[tuple[str, str], deque] = defaultdict(
            lambda: deque(maxlen=config.HISTORY_LEN)
        )
        self.last_seen: dict[str, float] = {}
        self.offline: set[str] = set()  # set via MQTT Last Will
        self.emergencies: dict[str, EmergencyEvent] = {}
        self.signals: dict[str, dict] = {}  # iid -> last command and controller state
        self.devices: dict[str, dict] = {}  # "edge/lozan", "ai", ... -> last heartbeat
        self.ai_runtime: dict | None = None  # the ai-bridge's `runtime` block (ADR 0009)
        self.sim_metrics: dict | None = None  # the twin's last `ai/metrics` (ADR 0011)
        self.sim_trail: deque[dict] = deque(maxlen=900)  # MFD trail of the current run
        self.links: dict[str, Link] = {}
        self.mqtt_connected = False
        self.msg_count = 0
        self.rejected_count = 0
        self.duplicate_count = 0
        self._seen: OrderedDict[UUID, None] = OrderedDict()
        self.started = time.time()

    # ---- ingestion -------------------------------------------------------
    def is_duplicate(self, message_id: UUID) -> bool:
        """True if this message arrived before (QoS 1 can deliver twice)."""
        if message_id in self._seen:
            self.duplicate_count += 1
            return True
        self._seen[message_id] = None
        if len(self._seen) > config.SEEN_MESSAGES:
            self._seen.popitem(last=False)
        return False

    def ingest(self, msg: Message) -> list[dict]:
        """Store one contract message; returns one reading dict per approach."""
        out = []
        for r in readings_from_queue(msg):
            reading = r.model_dump(mode="json")
            self.latest[r.intersection_id][r.approach] = reading
            self.history[(r.intersection_id, r.approach)].append(
                (reading["ts"], r.queue_length_m, r.occupancy_pct)
            )
            out.append(reading)
        iid = msg.body.intersection_id
        self.last_seen[iid] = time.time()
        self.offline.discard(iid)
        self.msg_count += 1
        return out

    def set_emergency(self, ev: EmergencyEvent) -> None:
        if ev.active:
            self.emergencies[ev.vehicle_id] = ev
        else:
            self.emergencies.pop(ev.vehicle_id, None)

    # ---- views -----------------------------------------------------------
    def intersection_status(self, iid: str) -> str:
        if iid in self.offline:
            return "offline"
        if time.time() - self.last_seen.get(iid, 0) > config.STALE_AFTER_S:
            return "stale"
        return "online"

    def intersection_view(self, iid: str) -> dict:
        arms = self.latest.get(iid, {})
        return {
            "intersection_id": iid,
            "status": self.intersection_status(iid),
            "approaches": arms,
            "total_queue_m": round(sum(a["queue_length_m"] for a in arms.values()), 1),
        }

    def all_views(self) -> list[dict]:
        return [self.intersection_view(i) for i in sorted(self.latest)]

    def metrics(self) -> dict:
        views = self.all_views()
        # Queue KPIs are defined on the pilot intersections only.
        queues = [v["total_queue_m"] for v in views if v["intersection_id"] in PILOTS]
        return {
            "uptime_s": round(time.time() - self.started),
            "messages_ingested": self.msg_count,
            "messages_rejected": self.rejected_count,
            "messages_duplicate": self.duplicate_count,
            "intersections": len(views),
            "online": sum(v["status"] == "online" for v in views),
            "stale": sum(v["status"] == "stale" for v in views),
            "offline": sum(v["status"] == "offline" for v in views),
            "avg_total_queue_m": round(sum(queues) / len(queues), 1) if queues else 0.0,
            "active_emergencies": len(self.emergencies),
        }

    def prometheus(self, ws_clients: int) -> dict[str, tuple[str, float]]:
        """name -> (metric type, value) for /prometheus."""
        m = self.metrics()
        return {
            "uptime_seconds": ("gauge", m["uptime_s"]),
            "mqtt_connected": ("gauge", int(self.mqtt_connected)),
            "websocket_clients": ("gauge", ws_clients),
            "messages_ingested_total": ("counter", m["messages_ingested"]),
            "messages_rejected_total": ("counter", m["messages_rejected"]),
            "messages_duplicate_total": ("counter", m["messages_duplicate"]),
            "intersections_online": ("gauge", m["online"]),
            "intersections_stale": ("gauge", m["stale"]),
            "intersections_offline": ("gauge", m["offline"]),
            "active_emergencies": ("gauge", m["active_emergencies"]),
        }


def default_links() -> dict[str, Link]:
    """Placeholder demo network. Replace with IE1's real capacities / free-flow times
    (or load from a JSON exported from CE1's SUMO network)."""
    demo = [
        Link(id="alsancak_konak_main", t0_s=240, capacity_vph=1800, volume_vph=1500),
        Link(id="alsancak_alt_a", t0_s=200, capacity_vph=900, volume_vph=200),
        Link(id="alt_a_to_konak", t0_s=160, capacity_vph=900, volume_vph=200),
        Link(id="cankaya_link", t0_s=300, capacity_vph=1200, volume_vph=600),
    ]
    return {link.id: link for link in demo}
