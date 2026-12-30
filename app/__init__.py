"""Builds the Flask application."""
from __future__ import annotations

import os
import secrets
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from flask import Flask, abort, g, render_template, request
from werkzeug.exceptions import HTTPException

from app.adapters.summary_writer import MODEL, SummaryWriter
from app.db import create_tables
from app.web import lecturer, public, student
from app.web.context import wants_json

INSTANCE = Path(__file__).parent.parent / "instance"
ZONE = ZoneInfo("Asia/Jerusalem")
CSP = ("default-src 'self'; img-src 'self' https://tile.openstreetmap.org; object-src 'none'; base-uri 'none';"
       " form-action 'self'; frame-ancestors 'none'")


def _secret_key(folder: Path) -> str:
    """SECRET_KEY from the environment, else one created once and kept next to the database."""
    if key := os.environ.get("SECRET_KEY"):
        return key
    path = folder / "secret_key"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    return path.read_text()


def _summary_writer() -> SummaryWriter | None:
    """None without a key: lecturers then write their summaries themselves."""
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    return SummaryWriter(key, os.environ.get("SUMMARY_MODEL", MODEL)) if key else None


def create_app(database: str | None = None, secret_key: str | None = None, now: Callable[[], float] = time.time,
               student_domain: str | None = None, data_dir: str | Path = INSTANCE,
               summary_writer: SummaryWriter | None = None) -> Flask:
    folder = Path(data_dir)
    folder.mkdir(exist_ok=True)
    app = Flask(__name__, instance_path=str(folder.resolve()))
    app.config.update(
        SECRET_KEY=secret_key or _secret_key(folder),
        DATABASE=database or os.environ.get("DATABASE", str(folder / "hereornot.db")),
        PUBLIC_URL=os.environ.get("PUBLIC_URL", "").rstrip("/"),  # address phones use, written in the QR code
        STUDENT_DOMAIN=student_domain or os.environ.get("STUDENT_DOMAIN", "msmail.ariel.ac.il"),
        LECTURER_CODE=os.environ.get("LECTURER_CODE", ""),  # needed to sign up as a lecturer; must be set online
        NOW=now,
        SUMMARY_WRITER=summary_writer or _summary_writer(),
        MAX_CONTENT_LENGTH=16 * 1024,
        PERMANENT_SESSION_LIFETIME=timedelta(days=180),
        SESSION_COOKIE_SAMESITE="Lax",
    )
    create_tables(app.config["DATABASE"])
    for module in (public, lecturer, student):
        app.register_blueprint(module.bp)

    @app.before_request
    def same_site_only() -> None:
        if request.method == "POST" and request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            abort(403)

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Permissions-Policy"] = "camera=(self), geolocation=(self), microphone=()"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.teardown_appcontext
    def close_database(_error) -> None:
        if db := g.pop("db", None):
            db.close()

    @app.errorhandler(HTTPException)
    def http_error(error: HTTPException):
        text = {404: "This page does not exist, or it is not yours.", 403: "This action was refused."}.get(
            error.code, "Something went wrong. Please try again.")
        if wants_json():
            return {"error": text}, error.code
        return render_template("shared/error.html", text=text), error.code

    @app.template_filter("when")
    def when(timestamp: float) -> str:
        return datetime.fromtimestamp(timestamp, ZONE).strftime("%d/%m/%Y %H:%M")

    return app
