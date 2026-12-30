"""Student pages: home and scanner."""
from __future__ import annotations

from flask import Blueprint, abort, g, jsonify, redirect, render_template, request, session, url_for

from app.services.animated_code import AnimatedCode
from app.services.location import Position
from app.services.summaries import render, title
from app.web.context import attendance, check_ins, comments, device, login_required, now, polls, summaries

bp = Blueprint("student", __name__)
LONGEST_COMMENT = 500


@bp.get("/student/")
@login_required("student")
def home():
    return render_template("student/home.html")


@bp.get("/student/attendance")
@login_required("student")
def history():
    return render_template("student/history.html", history=check_ins().of_student(g.user["login"]))


@bp.get("/student/poll")
@login_required("student")
def poll_page():
    return render_template("student/poll.html")


@bp.get("/student/comment")
@login_required("student")
def comment_page():
    return render_template("student/comment.html")


@bp.get("/student/summaries")
@login_required("student")
def summary_list():
    found = [{**row, "title": title(row["text"])} for row in map(dict, summaries().for_student(g.user["login"]))]
    return render_template("student/summaries.html", summaries=found)


@bp.get("/student/summaries/<int:session_id>")
@login_required("student")
def summary(session_id: int):
    found = summaries().for_student(g.user["login"], session_id) or abort(404)
    return render_template("student/summary.html", summary=found[0], html=render(found[0]["text"]), title=title(found[0]["text"]))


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


@bp.post("/student/comment")
@login_required("student")
def comment():
    body = request.get_json()
    session_id, text = (body.get("session"), body.get("text")) if isinstance(body, dict) else (None, None)
    if type(session_id) is not int or not 0 < session_id < 2**62 or not isinstance(text, str):
        abort(400)
    text = text.encode("utf-8", "ignore").decode().strip()[:LONGEST_COMMENT]  # half an emoji cannot be stored
    if not text:
        abort(400)
    return jsonify(result=comments().add(session_id, g.user["login"], text, now()))
