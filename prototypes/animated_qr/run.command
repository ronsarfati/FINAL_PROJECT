#!/usr/bin/env bash
# Double-click: starts the test server and an https address for phones (they need https for the camera).
# First choice: a temporary public address. If it does not work: this computer's address, for phones on the same Wi-Fi.
# WIFI=1 skips the public address.
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
cd "$(dirname "$0")" || exit 1
export PORT="${PORT:-5070}"
PYTHON="${PYTHON:-../../../ex2-team/.venv/bin/python}"  # Flask and qrcode are already installed there
[ -x "$PYTHON" ] || { echo "Python environment not found: $PYTHON"; exit 1; }
curl -fsS --max-time 2 "http://127.0.0.1:$PORT/ping" >/dev/null 2>&1 && { echo "Port $PORT is busy: the test is already running."; exit 1; }

WORK="$(mktemp -d -t animated-qr)" || exit 1
TUNNEL=""; SERVER=""
stop_tunnel() { [ -n "$TUNNEL" ] && kill "$TUNNEL" 2>/dev/null; TUNNEL=""; }
cleanup() { trap - EXIT; [ -n "$SERVER" ] && kill "$SERVER" 2>/dev/null; stop_tunnel; rm -rf "$WORK"; }
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

URL=""
if [ -z "$WIFI" ] && command -v cloudflared >/dev/null; then
  echo "Creating a public address (up to 1 minute)..."
  cloudflared tunnel --no-autoupdate --url "http://127.0.0.1:$PORT" >"$WORK/log" 2>&1 &
  TUNNEL=$!
  # Cloudflare can announce an address that never appears on the internet: ask its own name server
  # (asking the usual one too early would make it remember "not found").
  NAME_SERVER="$(dig +short +time=2 +tries=1 NS trycloudflare.com | head -n 1)"
  END=$((SECONDS + 45))
  while [ $SECONDS -lt $END ] && kill -0 "$TUNNEL" 2>/dev/null; do
    NAME="$(sed -nE 's|.*https://([A-Za-z0-9-]+\.trycloudflare\.com).*|\1|p' "$WORK/log" | head -n 1)"
    if [ -n "$NAME" ] && dig "@$NAME_SERVER" +short +time=2 +tries=1 "$NAME" | grep -qE '^[0-9.]+$'; then
      URL="https://$NAME"; break
    fi
    sleep 1
  done
fi

if [ -z "$URL" ]; then
  stop_tunnel
  WIFI_IP="$(ipconfig getifaddr "$(route -n get default 2>/dev/null | awk '/interface:/{print $2}')")"
  [ -n "$WIFI_IP" ] || { echo "No public address and no Wi-Fi. Connect to a Wi-Fi or your phone's hotspot and try again."; exit 1; }
  export WIFI_IP TLS_CERT="$WORK/cert.pem" TLS_KEY="$WORK/key.pem"
  openssl req -x509 -newkey rsa:2048 -nodes -days 7 -subj "/CN=Animated QR test" -addext "subjectAltName=IP:$WIFI_IP" \
    -addext "extendedKeyUsage=serverAuth" -keyout "$TLS_KEY" -out "$TLS_CERT" 2>/dev/null || { echo "Could not create the certificate."; exit 1; }
  URL="https://$WIFI_IP:$((PORT + 1))"
fi

BASE_URL="$URL" PYTHONDONTWRITEBYTECODE=1 "$PYTHON" server.py >"$WORK/server.log" 2>&1 &
SERVER=$!
for _ in $(seq 20); do curl -fsS --max-time 2 "http://127.0.0.1:$PORT/ping" >/dev/null 2>&1 && break; sleep 0.5; done
kill -0 "$SERVER" 2>/dev/null || { echo "The test server did not start:"; tail -n 3 "$WORK/server.log"; exit 1; }
[ -n "$NO_OPEN" ] || open "http://localhost:$PORT/projector"
echo; echo "Phone address: $URL"
if [ -n "$WIFI_IP" ]; then
  echo "The public address did not work, so the phone must be on the SAME WI-FI as this computer."
  echo "The phone will say the connection is not private. That is expected here: tap Show Details, then visit this website."
fi
echo "Keep this window open. Close it to stop the test."
while kill -0 "$SERVER" 2>/dev/null && { [ -z "$TUNNEL" ] || kill -0 "$TUNNEL" 2>/dev/null; }; do sleep 1; done
echo "The test stopped."; exit 1
