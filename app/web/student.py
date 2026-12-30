"""Student pages: home and scanner."""
from __future__ import annotations

from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, session, url_for

from app.services.animated_code import AnimatedCode
from app.services.location import Position
from app.web.context import attendance, check_ins, device, login_required, polls

bp = Blueprint("student", __name__)


@bp.get("/student/")
@login_required("student")
def home():
    return render_template("student/home.html", history=check_ins().of_student(g.user["login"]))


@bp.get("/s/<int:session_id>")
def from_qr(session_id: int):
    """Opened by the phone's own camera app: one code only, so it proves nothing yet."""
    session["scanned"] = session_id
    return redirect(url_for(".scan", session_id=session_id) if "student" in session else url_for("public.sign_up", role="student"))


@bp.get("/student/scan")
@login_required("student")
def scan():
    session.pop("scanned", None)
    device()
    return render_template("student/scan.html", required=AnimatedCode.REQUIRED)


@bp.post("/api/check-in")
@login_required("student")
def check_in():
    body = request.get_json()
    if not isinstance(body, dict):
        abort(400)
    codes, session_id = body.get("codes"), body.get("session")
    if (type(session_id) is not int or not 0 < session_id < 2**62
            or not isinstance(codes, list) or len(codes) > 10 or not all(isinstance(c, str) for c in codes)):
        abort(400)
    outcome = attendance().check_in(session_id, g.user["login"], device(), codes, Position.parse(body.get("position")),
                                    denied=body.get("denied") is True)
    return jsonify(status=outcome.status, reason=outcome.reason)


@bp.get("/student/live")
@login_required("student")
def live():
    return jsonify(polls().for_student(g.user["login"]))


@bp.post("/student/vote")
@login_required("student")
def vote():
    body = request.get_json()
    poll, choice = (body.get("poll"), body.get("choice")) if isinstance(body, dict) else (None, None)
    if any(type(n) is not int or not 0 <= n < 2**62 for n in (poll, choice)):
        abort(400)
    if not polls().vote(poll, g.user["login"], choice):
        abort(409)
    return jsonify(ok=True)
