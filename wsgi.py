"""Entry point online (gunicorn). On your own computer, use run.command instead."""
import os
from pathlib import Path

from app import create_app

MIN_CODE = 10


def online_app(environ=os.environ):
    """The app behind the host's https proxy. Refuses to start with a setting that would lose data or open the site."""
    if len(environ.get("LECTURER_CODE", "")) < MIN_CODE:
        raise SystemExit(f"Set LECTURER_CODE ({MIN_CODE} characters or more): without it, anyone could become a lecturer.")
    folder = environ.get("DATA_DIR") or environ.get("RAILWAY_VOLUME_MOUNT_PATH")
    if not folder or not Path(folder).is_dir():
        raise SystemExit("Attach a volume first: without it, accounts and attendance are lost at each update.")
    app = create_app(data_dir=folder)
    app.config["SESSION_COOKIE_SECURE"] = True
    app.wsgi_app = _behind_proxy(app.wsgi_app)
    return app


def _behind_proxy(wsgi_app):
    """The proxy speaks https to the browser and http to us: restore the real scheme and the visitor's address."""
    def wrapper(environ, start_response):
        environ["wsgi.url_scheme"] = "https"
        environ["REMOTE_ADDR"] = environ.get("HTTP_X_REAL_IP") or environ.get("REMOTE_ADDR", "")
        return wsgi_app(environ, start_response)
    return wrapper
