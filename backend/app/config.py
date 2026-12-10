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

# Subscriptions (shared/contracts/mqtt_topics.md, DRAFT v0.2.0):
#   {prefix}/edge/{intersection_id}/queue        queue_telemetry   edge -> backend
#   {prefix}/edge/{intersection_id}/status       device_status     edge -> backend (retained)
#   {prefix}/emergency/request                   emergency_request verified, backend -> ai/dashboard
QUEUE_TOPIC = f"{MQTT_TOPIC_PREFIX}/edge/+/queue"
STATUS_TOPIC = f"{MQTT_TOPIC_PREFIX}/edge/+/status"
EMERGENCY_TOPIC = f"{MQTT_TOPIC_PREFIX}/emergency/request"

HISTORY_LEN = 300  # samples kept per approach
SEEN_MESSAGES = 10_000  # message ids remembered to drop QoS 1 duplicates
STALE_AFTER_S = 10.0  # no data for this long -> intersection flagged stale
