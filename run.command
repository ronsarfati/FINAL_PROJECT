#!/usr/bin/env bash
# Double-click: starts HereOrNot on this Mac, for phones on the same Wi-Fi (or on the phone's hotspot).
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
cd "$(dirname "$0")" || exit 1
export PORT="${PORT:-5090}" PYTHONDONTWRITEBYTECODE=1
PYTHON="${PYTHON:-.venv/bin/python}"
[ -x "$PYTHON" ] || { echo "Python environment not found. See README.md."; exit 1; }
curl -fsS --max-time 2 "http://127.0.0.1:$PORT/ping" >/dev/null 2>&1 && { echo "Already running: http://localhost:$PORT"; exit 1; }

mkdir -p instance
WIFI_IP="$(ipconfig getifaddr "$(route -n get default 2>/dev/null | awk '/interface:/{print $2}')")"
if [ -n "$WIFI_IP" ]; then
  # Same certificate as last time while the address is the same: the phone then accepts it only once.
  export WIFI_IP TLS_CERT="instance/cert-$WIFI_IP.pem" TLS_KEY="instance/key-$WIFI_IP.pem"
  if ! openssl x509 -in "$TLS_CERT" -noout -checkend 86400 >/dev/null 2>&1; then
    (umask 077; openssl req -x509 -newkey rsa:2048 -nodes -days 90 -subj "/CN=HereOrNot test" -addext "subjectAltName=IP:$WIFI_IP" \
      -addext "extendedKeyUsage=serverAuth" -keyout "$TLS_KEY" -out "$TLS_CERT" 2>/dev/null) || { echo "Could not create the certificate."; exit 1; }
  fi
  export PUBLIC_URL="https://$WIFI_IP:$((PORT + 1))"
else
  echo "No Wi-Fi: only this computer can open the site."
fi

"$PYTHON" serve.py >instance/server.log 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null' EXIT
trap 'exit 130' INT TERM HUP
for _ in $(seq 20); do curl -fsS --max-time 2 "http://127.0.0.1:$PORT/ping" >/dev/null 2>&1 && break; sleep 0.5; done
kill -0 "$SERVER" 2>/dev/null || { echo "The server did not start:"; tail -n 3 instance/server.log; exit 1; }
[ -n "$NO_OPEN" ] || open "http://localhost:$PORT"
echo "Lecturer, on this Mac:  http://localhost:$PORT"
[ -n "$PUBLIC_URL" ] && echo "Phones, same Wi-Fi:     $PUBLIC_URL" && echo "The phone warns that the connection is not private: expected here. Tap Show Details, then visit this website."
echo "Keep this window open. Close it to stop."
wait "$SERVER"
