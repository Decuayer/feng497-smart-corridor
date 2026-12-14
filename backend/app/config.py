import os

MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_USERNAME = os.getenv("MQTT_USERNAME", "") or None
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD", "") or None
MQTT_USE_TLS = os.getenv("MQTT_USE_TLS", "false").lower() == "true"
# CA that signed the broker certificate (PEM). Empty = the system CA store.
MQTT_CA_FILE = os.getenv("MQTT_CA_FILE", "") or None
# Topic tree prefix (shared/contracts/mqtt_topics.md).
MQTT_TOPIC_PREFIX = os.getenv("MQTT_TOPIC_PREFIX", "izmir/corridor/v1").strip("/")
MQTT_ENABLED = os.getenv("MQTT_ENABLED", "true").lower() == "true"
# Built-in fake data (no Mosquitto needed). Use with MQTT_ENABLED=false.
DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"
# DEMO_MODE only: the demo camera goes STALE and OFFLINE once per 5 minutes. false keeps it
# ONLINE (presentations).
DEMO_CAMERA_OUTAGES = os.getenv("DEMO_CAMERA_OUTAGES", "true").lower() == "true"

# ---- authentication -------------------------------------------------------------
# AUTH_ENABLED=false turns the login requirement off. Only accepted with DEMO_MODE=true.
AUTH_ENABLED = os.getenv("AUTH_ENABLED", "true").lower() == "true"
JWT_SECRET = os.getenv("JWT_SECRET", "")  # 32+ random characters; required outside DEMO_MODE
JWT_EXPIRE_MIN = int(os.getenv("JWT_EXPIRE_MIN", "480"))
# "name:password:role;name2:password2:role2"; role = viewer | operator | admin; no ':' or ';' in
# passwords. Required outside DEMO_MODE.
AUTH_USERS = os.getenv("AUTH_USERS", "")
# Origins (comma separated) of the dashboards that browsers may use against this API.
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]
WS_TICKET_TTL_S = 30
LOGIN_MAX_FAILS = 5  # per IP+username per window (the per-IP limit is 4x this)
LOGIN_WINDOW_S = 60

# Topics relative to the prefix, with their QoS (shared/contracts/mqtt_topics.md, DRAFT v0.2.0).
SUBSCRIPTIONS = (
    ("edge/+/queue", 0),
    ("edge/+/status", 1),
    ("v2i/emergency/raw", 1),
    ("v2i/status", 1),
    ("ai/+/signal_command", 1),
    ("ai/status", 1),
    ("ai/briefing", 1),
    ("control/+/state", 1),
    ("control/+/status", 1),
    ("logs/+", 1),
    # DRAFT: live IZUM cameras, observability only (app/cameras.py).
    ("edge/cameras/+/observation", 0),
    ("edge/cameras/+/health", 1),
)
HEARTBEAT_S = 10.0

# ---- emergencies and signal commands ------------------------------------------------
# Transponder keys: "vehicle_id:hex_key;..." (32+ bytes). Empty = every V2I frame is rejected.
V2I_KEYS = os.getenv("V2I_KEYS", "")
V2I_MAX_AGE_S = float(os.getenv("V2I_MAX_AGE_S", "10"))
EMERGENCY_TIMEOUT_S = 30.0  # a trip without updates for this long is ended
RECOVERY_WINDOW_S = 300.0  # recovery commands may follow the end of a trip for this long
COMMAND_MAX_AGE_S = 5.0  # older signal commands are rejected
LOG_HISTORY = 5000
COMMAND_HISTORY = 1000
BRIEFING_HISTORY = 20

HISTORY_LEN = 300  # samples kept per approach
SEEN_MESSAGES = 10_000  # message ids remembered to drop QoS 1 duplicates
STALE_AFTER_S = 10.0  # no data for this long -> intersection flagged stale

# ---- live IZUM cameras: observability only, never control (app/cameras.py) --------------------
CAMERA_STALE_AFTER_S = float(os.getenv("CAMERA_STALE_AFTER_S", "10"))  # no observation -> stale
CAMERA_HISTORY_LEN = int(os.getenv("CAMERA_HISTORY_LEN", "600"))  # 1 Hz samples kept per lane
CAMERA_MAX_TRACKED = int(os.getenv("CAMERA_MAX_TRACKED", "50"))  # cameras outside the registry too
CAMERA_WS_MAX_HZ = float(os.getenv("CAMERA_WS_MAX_HZ", "1"))  # `camera` events per camera and s
