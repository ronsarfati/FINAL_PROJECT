"""Lecturer pages: courses, room position, projector, live attendance."""
from __future__ import annotations

import io
import json
import re
import secrets

import qrcode
from flask import Blueprint, Response, abort, current_app, g, jsonify, redirect, render_template, request, send_file, url_for

from app.adapters.face_finder import find_faces
from app.services.attendance import PERIOD_MS, code_of
from app.errors import UserError
from app.services.class_list import read_class_list
from app.services.export import course_workbook
from app.services.location import RADIUS_M, Position
from app.services.polls import MAX_OPTIONS, read_poll
from app.services.summaries import MAX_BYTES, MAX_PAGES, MAX_TEXT, clean, known_language, read_sources, render, start as start_summary, title
from app.web.context import accounts, attendance, check_ins, comments, courses, login_required, now, polls, summaries

bp = Blueprint("lecturer", __name__, url_prefix="/lecturer")
MAX_PHOTO = 5 * 1024 * 1024
MAX_FRAMES = 512 * 1024
AHEAD_MS = 8000  # codes sent in advance to the projector, so a slow request never freezes the animation


def _course(course_id: int):
    return courses().get(course_id, g.user["id"]) or abort(404)


def _session(session_id: int):
    return courses().session(session_id, g.user["id"]) or abort(404)


def qr_rows(text: str) -> list[str]:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=0)
    qr.add_data(text)
    qr.make(fit=True)
    return ["".join("1" if cell else "0" for cell in row) for row in qr.get_matrix()]


@bp.get("/")
@login_required("lecturer")
def home():
    mine = courses().of_lecturer(g.user["id"])
    waiting = {course["open_session"]: comments().waiting(course["open_session"]) for course in mine if course["open_session"]}
    return render_template("lecturer/home.html", courses=mine, comments=waiting)


@bp.post("/courses")
@login_required("lecturer")
def add_course():
    name = " ".join(request.form.get("name", "").split())[:80]
    if not name:
        return redirect(url_for(".home"))
    return redirect(url_for(".course", course_id=courses().add(g.user["id"], name)))


@bp.get("/courses/<int:course_id>")
@login_required("lecturer")
def course(course_id: int):
    found = _course(course_id)
    sessions = courses().sessions(course_id)
    current = next((s for s in sessions if s["closed_at"] is None), None)
    return render_template("lecturer/course.html", course=found, sessions=sessions, current=current, radius=RADIUS_M)


@bp.post("/courses/<int:course_id>/location")
@login_required("lecturer")
def set_location(course_id: int):
    _course(course_id)
    try:
        raw = {"lat": float(request.form["lat"]), "lon": float(request.form["lon"]), "accuracy": 0}
    except (KeyError, ValueError):
        abort(400)
    room = Position.parse(raw) or abort(400)
    courses().set_location(course_id, "check" in request.form, room.lat, room.lon)
    return redirect(url_for(".course", course_id=course_id, saved=1))


def _students_page(course_id: int, message: str = "", good: bool = True):
    return render_template("lecturer/students.html", course=_course(course_id), students=courses().students(course_id), message=message,
                           good=good, domain=current_app.config["STUDENT_DOMAIN"]), 200 if good else 400


@bp.get("/courses/<int:course_id>/students")
@login_required("lecturer")
def students(course_id: int):
    return _students_page(course_id)


@bp.post("/courses/<int:course_id>/students")
@login_required("lecturer")
def import_students(course_id: int):
    _course(course_id)
    request.max_content_length = 2 * 1024 * 1024
    file = request.files.get("file")
    data = (file.read() if file else b"") or request.form.get("text", "").encode()
    domain = current_app.config["STUDENT_DOMAIN"]
    try:
        found, skipped = read_class_list(data, domain)
    except UserError as problem:
        return _students_page(course_id, str(problem), good=False)
    if not found:
        return _students_page(course_id, f"No e-mail ending in @{domain} was found.", good=False)
    courses().add_to_list(course_id, found)
    message = f"{len(found)} student{'' if len(found) == 1 else 's'} on the list."
    if skipped:
        message += f" Lines without a university e-mail, skipped: {', '.join(map(str, skipped[:20]))}{'...' if len(skipped) > 20 else ''}."
    return _students_page(course_id, message)


@bp.post("/courses/<int:course_id>/students/<any(remove, free):action>")
@login_required("lecturer")
def change_student(course_id: int, action: str):
    _course(course_id)
    student = next((s for s in courses().students(course_id) if s["email"] == request.form.get("email")), None) or abort(404)
    if action == "remove":
        courses().remove_from_list(course_id, student["email"])
        return _students_page(course_id, f"{student['name']} is no longer on the list.")
    accounts().free_student(student["email"])
    return _students_page(course_id, f"The account of {student['name']} was deleted. They can sign up again; attendance is kept.")


@bp.get("/courses/<int:course_id>/attendance.xlsx")
@login_required("lecturer")
def export(course_id: int):
    found = _course(course_id)
    rolls = [(session, check_ins().roll(session)) for session in reversed(courses().sessions(course_id))]
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", found["name"])
    book = course_workbook(rolls, {session["id"]: polls().of_session(session["id"]) for session, _ in rolls},
                           {session["id"]: comments().of_session(session["id"]) for session, _ in rolls})
    return send_file(io.BytesIO(book), as_attachment=True, download_name=f"Attendance - {name}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@bp.post("/courses/<int:course_id>/start")
@login_required("lecturer")
def start(course_id: int):
    session_id = courses().open_session(_course(course_id), secrets.token_hex(32), now())
    return redirect(url_for(".projector", session_id=session_id))


@bp.post("/sessions/<int:session_id>/close")
@login_required("lecturer")
def close(session_id: int):
    _session(session_id)
    polls().close(session_id, now())
    courses().close_session(session_id, now())
    polls().close(session_id, now())  # one asked from another tab in between
    comments().forget_authors(session_id)
    return redirect(url_for(".session_page", session_id=session_id))


@bp.get("/sessions/<int:session_id>/projector")
@login_required("lecturer")
def projector(session_id: int):
    session = _session(session_id)
    if session["closed_at"] is not None:
        return redirect(url_for(".session_page", session_id=session_id))
    return render_template("lecturer/projector.html", session=session, address=_public_url())


def _public_url() -> str:
    return current_app.config["PUBLIC_URL"] or request.host_url.rstrip("/")


@bp.get("/sessions/<int:session_id>/frames")
@login_required("lecturer")
def frames(session_id: int):
    """The next codes. Only the lecturer of the course can read them."""
    session = _session(session_id)
    if session["closed_at"] is not None:
        return jsonify(closed=True)
    code, now_ms = code_of(session), now() * 1000
    first = code.slot_at(now_ms)
    return jsonify(now_ms=now_ms, period_ms=PERIOD_MS, present=check_ins().present_count(session_id), frames=[
        {"slot": slot, "rows": qr_rows(f"{_public_url()}/s/{session_id}?k={code.code(slot)}")}
        for slot in range(first, first + AHEAD_MS // PERIOD_MS)])


@bp.get("/sessions/<int:session_id>")
@login_required("lecturer")
def session_page(session_id: int):
    return render_template("lecturer/session.html", session=_session(session_id))


@bp.get("/sessions/<int:session_id>/live")
@login_required("lecturer")
def live(session_id: int):
    session = _session(session_id)
    return jsonify(closed=session["closed_at"] is not None, students=[dict(row) for row in check_ins().roll(session)],
                   photo=None if session["heads"] is None else {"heads": session["heads"], "found": session["heads_found"], "at": session["heads_at"], "kept": bool(session["has_photo"])},
                   comments=comments().waiting(session_id))


@bp.get("/sessions/<int:session_id>/photo")
@login_required("lecturer")
def photo(session_id: int):
    return render_template("lecturer/photo.html", session=_session(session_id), present=check_ins().present_count(session_id))


@bp.get("/sessions/<int:session_id>/photo.jpg")
@login_required("lecturer")
def photo_file(session_id: int):
    _session(session_id)
    kept = courses().photo(session_id) or abort(404)
    return Response(kept["jpeg"], mimetype="image/jpeg")


@bp.get("/sessions/<int:session_id>/faces")
@login_required("lecturer")
def kept_faces(session_id: int):
    session = _session(session_id)
    kept = courses().photo(session_id) or abort(404)
    return jsonify(frames=json.loads(kept["frames"]), found=session["heads_found"], at=session["heads_at"])


@bp.post("/sessions/<int:session_id>/faces")
@login_required("lecturer")
def faces(session_id: int):
    """Find the faces on the photo sent as the request body, and keep both with the session."""
    _session(session_id)
    request.max_content_length = MAX_PHOTO
    jpeg = request.get_data()
    try:
        frames = [[*box, 0] for box in find_faces(jpeg)]
    except UserError as problem:
        return jsonify(error=str(problem)), 400
    taken_at = now()
    courses().save_photo(session_id, jpeg, frames, taken_at)
    return jsonify(frames=frames, found=len(frames), at=taken_at)


def _is_frame(value) -> bool:
    return (isinstance(value, list) and len(value) == 5 and all(type(n) in (int, float) and -1 <= n <= 2 for n in value)
            and value[4] in (0, 1))


@bp.post("/sessions/<int:session_id>/heads")
@login_required("lecturer")
def correct_faces(session_id: int):
    """The frames after the lecturer's corrections: their number is the number of people."""
    _session(session_id)
    request.max_content_length = MAX_FRAMES
    body = request.get_json()
    frames, taken_at = (body.get("frames"), body.get("at")) if isinstance(body, dict) else (None, None)
    if not isinstance(frames, list) or len(frames) > 5000 or not all(map(_is_frame, frames)) or type(taken_at) not in (int, float):
        abort(400)
    if not courses().correct_frames(session_id, frames, taken_at):
        abort(409)
    return jsonify(ok=True)


@bp.post("/sessions/<int:session_id>/photo/delete")
@login_required("lecturer")
def delete_photo(session_id: int):
    _session(session_id)
    courses().delete_photo(session_id)
    return redirect(url_for(".session_page", session_id=session_id))


@bp.post("/sessions/<int:session_id>/students")
@login_required("lecturer")
def decide(session_id: int):
    body = request.get_json()
    present = body.get("present") if isinstance(body, dict) else None
    email = body.get("email") if isinstance(body, dict) else None
    if not isinstance(present, bool) or not isinstance(email, str):
        abort(400)
    if not attendance().decide(_session(session_id), email, present):
        abort(404)
    return jsonify(ok=True)


def _polls_page(session_id: int, error: str | None = None):
    found = polls().of_session(session_id)
    return render_template("lecturer/polls.html", session=_session(session_id), current=next((p for p in found if p["open"]), None),
                           ended=[p for p in found if not p["open"]], present=check_ins().in_class_count(session_id), most=MAX_OPTIONS,
                           error=error, form=request.form), 400 if error else 200


@bp.get("/sessions/<int:session_id>/polls")
@login_required("lecturer")
def polls_page(session_id: int):
    _session(session_id)
    return _polls_page(session_id)


@bp.get("/sessions/<int:session_id>/polls/live")
@login_required("lecturer")
def polls_live(session_id: int):
    _session(session_id)
    return jsonify(poll=next((p for p in polls().of_session(session_id) if p["open"]), None), present=check_ins().in_class_count(session_id))


@bp.post("/sessions/<int:session_id>/polls")
@login_required("lecturer")
def add_poll(session_id: int):
    _session(session_id)
    try:
        question, options = read_poll(request.form.get("question", ""), request.form.getlist("option"))
    except UserError as problem:
        return _polls_page(session_id, str(problem))
    polls().add(session_id, question, options, now())  # refused after a double click: the page shows the open poll
    return redirect(url_for(".polls_page", session_id=session_id))


@bp.post("/sessions/<int:session_id>/polls/end")
@login_required("lecturer")
def end_poll(session_id: int):
    _session(session_id)
    polls().close(session_id, now())
    return redirect(url_for(".polls_page", session_id=session_id))


@bp.post("/sessions/<int:session_id>/polls/<int:poll_id>/delete")
@login_required("lecturer")
def delete_poll(session_id: int, poll_id: int):
    _session(session_id)
    polls().delete(session_id, poll_id)
    return redirect(url_for(".polls_page", session_id=session_id))


@bp.get("/sessions/<int:session_id>/comments")
@login_required("lecturer")
def comments_page(session_id: int):
    return render_template("lecturer/comments.html", session=_session(session_id))


@bp.get("/sessions/<int:session_id>/comments/live")
@login_required("lecturer")
def comments_live(session_id: int):
    _session(session_id)
    return jsonify([dict(row) for row in comments().of_session(session_id)])


@bp.post("/sessions/<int:session_id>/comments/<int:comment_id>/<any(answer, reopen, delete):action>")
@login_required("lecturer")
def change_comment(session_id: int, comment_id: int, action: str):
    _session(session_id)
    if action == "delete":
        comments().delete(session_id, comment_id)
    else:
        comments().set_answered(session_id, comment_id, action == "answer")
    return jsonify(ok=True)


@bp.get("/summaries")
@login_required("lecturer")
def summary_list():
    return render_template("lecturer/summaries.html",
                           sessions=[{**row, "title": title(row["text"])} for row in map(dict, summaries().of_lecturer(g.user["id"]))])


def _summary_page(session_id: int, error: str | None = None):
    session, found = _session(session_id), summaries().get(session_id, now())
    return render_template("lecturer/summary.html", session=session, summary=found, html=render(found["text"]) if found else "", error=error,
                           ai=current_app.config["SUMMARY_WRITER"] is not None, form=request.form, most=MAX_BYTES, pages=MAX_PAGES,
                           longest=MAX_TEXT), 400 if error else 200


@bp.get("/sessions/<int:session_id>/summary")
@login_required("lecturer")
def summary_page(session_id: int):
    return _summary_page(session_id)


@bp.get("/sessions/<int:session_id>/summary/live")
@login_required("lecturer")
def summary_live(session_id: int):
    _session(session_id)
    found = summaries().get(session_id, now())
    return jsonify(writing=found is not None and found["state"] == "writing")


@bp.post("/sessions/<int:session_id>/summary/write")
@login_required("lecturer")
def write_summary(session_id: int):
    """Ask the AI for a draft. Nobody but the lecturer sees it before it is published."""
    _session(session_id)
    writer = current_app.config["SUMMARY_WRITER"] or abort(404)
    request.max_content_length = MAX_BYTES + 1024 * 1024  # room for the notes
    try:
        sources = read_sources([(file.filename, file.read()) for file in request.files.getlist("pdf") if file.filename], request.form.get("notes", ""))
        started_at = now()
        outcome = summaries().begin(session_id, g.user["id"], started_at)
        if outcome == "limit":
            raise UserError("You reached today's limit of AI summaries. Try again tomorrow, or write this one yourself.")
    except UserError as problem:
        return _summary_page(session_id, str(problem))
    if outcome == "ok":
        start_summary(current_app.config["DATABASE"], writer, session_id, started_at, sources, " ".join(clean(request.form.get("covered", "")).split())[:500],
                      known_language(request.form.get("language", "")), current_app.config["NOW"])
    return redirect(url_for(".summary_page", session_id=session_id))


@bp.post("/sessions/<int:session_id>/summary")
@login_required("lecturer")
def save_summary(session_id: int):
    _session(session_id)
    request.max_content_length = request.max_form_memory_size = 1024 * 1024
    text = clean(request.form.get("text", ""))
    if not text or len(text) > MAX_TEXT:
        return _summary_page(session_id, "This text is too long." if text else "Write the summary first.")
    if not summaries().save(session_id, text, now()):
        return _summary_page(session_id, "The AI is still writing this summary. Wait for the draft.")
    return redirect(url_for(".summary_page", session_id=session_id, saved=1))


@bp.post("/sessions/<int:session_id>/summary/<any(publish, hide, delete):action>")
@login_required("lecturer")
def change_summary(session_id: int, action: str):
    _session(session_id)
    if action == "delete":
        summaries().delete(session_id)
    else:
        summaries().publish(session_id, action == "publish")
    return redirect(url_for(".summary_page", session_id=session_id))
