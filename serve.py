"""Run on this computer: http for the lecturer here, https for phones on the same Wi-Fi (see run.command)."""
import os
import threading

from werkzeug.serving import make_server

from app import create_app

port = int(os.environ.get("PORT", "5000"))
app = create_app()
if wifi_ip := os.environ.get("WIFI_IP"):  # browsers refuse the camera and the location without https
    files = (os.environ["TLS_CERT"], os.environ["TLS_KEY"])
    phones = make_server(wifi_ip, port + 1, app, threaded=True, ssl_context=files)
    threading.Thread(target=phones.serve_forever, daemon=True).start()
app.run(host="127.0.0.1", port=port, threaded=True)
