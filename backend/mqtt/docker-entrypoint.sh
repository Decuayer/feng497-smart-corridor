#!/bin/sh
# Builds the broker's password file, ACL and listeners from environment variables, then starts
# it. Everything generated lives in /tmp inside the container. POSIX sh (Alpine image).
set -eu
umask 077

DIR=/tmp/mosquitto
PREFIX="${MQTT_TOPIC_PREFIX:-izmir/corridor/v1}"
mkdir -p "$DIR/conf.d"
: > "$DIR/passwd"

case "$PREFIX" in
  *[!A-Za-z0-9/_-]* | "" | /* | */)
    echo "MQTT_TOPIC_PREFIX must be a plain topic path, got '$PREFIX'" >&2
    exit 1 ;;
esac

add_user() { # name password
  if [ -n "$2" ]; then
    mosquitto_passwd -b "$DIR/passwd" "$1" "$2"
  else
    echo "account '$1' disabled (no password set)"
  fi
}

if [ -z "${MQTT_BACKEND_PASSWORD:-}" ]; then
  echo "MQTT_BACKEND_PASSWORD is not set: refusing to start" >&2
  exit 1
fi
add_user backend "$MQTT_BACKEND_PASSWORD"
add_user ai "${MQTT_AI_PASSWORD:-}"
add_user edge "${MQTT_EDGE_PASSWORD:-}"
add_user v2i "${MQTT_V2I_PASSWORD:-}"
add_user controller "${MQTT_CONTROLLER_PASSWORD:-}"
add_user simulator "${MQTT_SIMULATOR_PASSWORD:-}"

sed "s|@PREFIX@|$PREFIX|g" /mosquitto/config/acl.template > "$DIR/acl"

cat > "$DIR/conf.d/listeners.conf" <<CONF
listener 1883
protocol mqtt
listener 9001
protocol websockets
CONF

# TLS listener: only when a certificate is mounted (docker-compose.tls.yml).
if [ -f /mosquitto/certs/server.crt ]; then
  # The broker runs as an unprivileged user, so give it its own readable copy of the key.
  cp /mosquitto/certs/server.crt /mosquitto/certs/server.key "$DIR/"
  cat >> "$DIR/conf.d/listeners.conf" <<CONF
listener 8883
protocol mqtt
certfile $DIR/server.crt
keyfile $DIR/server.key
tls_version tlsv1.2
CONF
fi

chown -R mosquitto:mosquitto "$DIR"
exec mosquitto -c /mosquitto/config/mosquitto.conf
