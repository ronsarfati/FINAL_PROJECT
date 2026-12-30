"""Home page, sign up, log in, log out."""
from __future__ import annotations

import hmac

from flask import Blueprint, current_app, redirect, render_template, request, session, url_for

from app.errors import UserError
from app.web.context import accounts, remember

bp = Blueprint("public", __name__)
ROLE = "<any(lecturer, student):role>"


@bp.get("/")
def home():
    for role in ("lecturer", "student"):
        if role in session:
            return redirect(url_for(f"{role}.home"))
    return render_template("shared/home.html")


@bp.get("/ping")
def ping():
    return "ok"


def _account_page(role: str, new: bool):
    error = None
    if request.method == "POST":
        form = request.form
        login, password = form.get("login", ""), form.get("password", "")
        try:
            if new:
                expected = current_app.config["LECTURER_CODE"]
                if role == "lecturer" and not hmac.compare_digest(form.get("code", "").encode() if expected else b"", expected.encode()):
                    raise UserError("Wrong lecturer code. Ask the person who runs this site.")
                account_id = accounts().sign_up(role, form.get("name", ""), login, password)
            else:
                account_id = accounts().log_in(role, login, password, request.remote_addr or "")
            remember(role, account_id)
            scanned = session.pop("scanned", None)  # a student who came from the QR code goes back to that session
            if role == "student" and scanned:
                return redirect(url_for("student.scan", session_id=scanned))
            return redirect(url_for(f"{role}.home"))
        except UserError as problem:
            error = str(problem)
    return render_template("shared/account.html", role=role, new=new, error=error, form=request.form,
                           domain=current_app.config["STUDENT_DOMAIN"], needs_code=bool(current_app.config["LECTURER_CODE"])), 400 if error else 200


@bp.route(f"/{ROLE}/login", methods=["GET", "POST"])
def log_in(role: str):
    return _account_page(role, new=False)


@bp.route(f"/{ROLE}/signup", methods=["GET", "POST"])
def sign_up(role: str):
    return _account_page(role, new=True)


@bp.post(f"/{ROLE}/logout")
def log_out(role: str):
    session.pop(role, None)
    return redirect(url_for("public.home"))
