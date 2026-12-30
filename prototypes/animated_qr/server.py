"""Test server: a projector page (this computer only) and a scanner page (phones). Results stay in memory."""
from __future__ import annotations

import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime

import qrcode
from flask import Flask, abort, jsonify, render_template, request
from werkzeug.serving import make_server

from animated_code import AnimatedCode

PERIODS_MS = (300, 500, 1000)
SEATS = ("front", "middle", "back")
AHEAD_MS = 8000  # codes sent in advance to the projector, so a slow request never freezes the animation


def qr_rows(text: str) -> list[str]:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=0)
    qr.add_data(text)
    qr.make(fit=True)
    return ["".join("1" if cell else "0" for cell in row) for row in qr.get_matrix()]


def bounded_int(value: object) -> int:
    return max(0, min(value, 600_000)) if type(value) is int else 0


def create_app(base_url: str, secret: str | None = None, now_ms=lambda: time.time() * 1000) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4096
    secret = secret or secrets.token_hex(32)
    state = {"code": AnimatedCode(secret)}
    results: deque[dict] = deque(maxlen=200)

    @app.before_request
    def projector_is_local_only() -> None:
        # The projector receives future codes: phones must never get them. The tunnel connects from this computer but
        # keeps the public host name; a phone on the Wi-Fi can fake the host name but not its own address.
        local = request.host.split(":")[0] in ("localhost", "127.0.0.1") and request.remote_addr == "127.0.0.1"
        if request.path.startswith("/projector") and not local:
            abort(404)

    @app.get("/ping")
    def ping():
        return "ok"

    @app.get("/")
    @app.get("/s")
    def scanner():
        return render_template("scanner.html", required=AnimatedCode.REQUIRED)

    @app.get("/projector")
    def projector():
        return render_template("projector.html", base_url=base_url, periods=PERIODS_MS)

    @app.get("/projector/frames")
    def frames():
        code, now = state["code"], now_ms()
        first = code.slot_at(now)
        slots = range(first, first + AHEAD_MS // code.period_ms)
        return jsonify(now_ms=now, period_ms=code.period_ms, frames=[
            {"slot": slot, "rows": qr_rows(f"{base_url}/s?k={code.code(slot)}")} for slot in slots])

    @app.post("/projector/period")
    def set_period():
        period = (request.get_json(silent=True) or {}).get("period_ms")
        if period not in PERIODS_MS:
            abort(400)
        state["code"] = AnimatedCode(secret, period)
        return jsonify(period_ms=period)

    @app.get("/projector/results")
    def show_results():
        return jsonify(list(results))

    @app.post("/api/scan")
    def scan():
        body = request.get_json(silent=True)
        codes = body.get("codes") if isinstance(body, dict) else None
        if not isinstance(codes, list) or len(codes) > 10 or not all(isinstance(c, str) for c in codes):
            abort(400)
        verdict = state["code"].verify(codes, now_ms())
        agent = request.headers.get("User-Agent", "")
        phone = "iPhone" if "iPhone" in agent else "Android" if "Android" in agent else "computer"
        results.appendleft({
            "time": datetime.now().strftime("%H:%M:%S"), "phone": phone,
            "seat": body.get("seat") if body.get("seat") in SEATS else "?",
            "accepted": verdict.accepted, "reason": verdict.reason, "age_ms": verdict.age_ms,
            "period_ms": state["code"].period_ms, "total_ms": bounded_int(body.get("total_ms")),
        })
        return jsonify(accepted=verdict.accepted, reason=verdict.reason)

    return app


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5070"))
    url = os.environ.get("BASE_URL", f"http://localhost:{port}").rstrip("/")
    app = create_app(url)
    wifi_ip = os.environ.get("WIFI_IP")
    if wifi_ip:  # phones on the same Wi-Fi; https because browsers refuse the camera without it
        files = (os.environ["TLS_CERT"], os.environ["TLS_KEY"])
        phones = make_server(wifi_ip, port + 1, app, threaded=True, ssl_context=files)
        threading.Thread(target=phones.serve_forever, daemon=True).start()
    app.run(host="127.0.0.1", port=port, threaded=True)
