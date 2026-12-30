"""Excel file of a course: one sheet with everybody and every session, one with the details, one line per session, polls, comments."""
from __future__ import annotations

import io
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ZONE = ZoneInfo("Asia/Jerusalem")
COLOURS = {"Present": "D9F0E3", "To check": "FDEBC8", "Refused": "F8D7D7"}
REASONS = {
    "ok": "", "far": "Outside the zone", "vague": "Location not precise enough", "no_position": "No location",
    "denied": "Location not allowed on the phone", "not_listed": "Not on the class list", "same_phone": "Same phone as another student", "lecturer": "Set by the lecturer",
}


def _word(row: sqlite3.Row) -> str:
    if row["status"] == "refused" and row["reason"] != "lecturer":
        return "Refused"
    return {"present": "Present", "review": "To check"}.get(row["status"], "Absent")


def _local(timestamp: float) -> datetime:
    return datetime.fromtimestamp(timestamp, ZONE).replace(tzinfo=None, microsecond=0)  # Excel has no time zones


def _add(sheet, values: list) -> None:
    values = [ILLEGAL_CHARACTERS_RE.sub("", value) if isinstance(value, str) else value for value in values]  # Excel refuses control characters
    sheet.append(values)
    for cell, value in zip(sheet[sheet.max_row], values):
        if isinstance(value, str):
            cell.data_type = "s"  # a name such as "=1+1" stays a text, never a formula
        elif isinstance(value, datetime):
            cell.number_format = "dd/mm/yyyy hh:mm"
        if value in COLOURS:
            cell.fill = PatternFill("solid", fgColor=COLOURS[value])


def _finish(sheet, widths: list[int], frozen: str) -> None:
    for number, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(number)].width = width
    for cell in sheet[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = frozen
    sheet.auto_filter.ref = sheet.dimensions


def course_workbook(rolls: list[tuple[sqlite3.Row, list[sqlite3.Row]]], polls: dict[int, list[dict]],
                    comments: dict[int, list[sqlite3.Row]]) -> bytes:
    """`rolls`: each session, oldest first, with its list of students. `polls` (newest first) and `comments`: by session number."""
    book = Workbook()
    summary, details, days = book.active, book.create_sheet("Details"), book.create_sheet("Sessions")
    summary.title = "Attendance"
    students = {row["email"]: row for _, roll in rolls for row in roll}
    words = {(session["id"], row["email"]): _word(row) for session, roll in rolls for row in roll}

    _add(summary, ["Student", "E-mail", *(_local(session["opened_at"]) for session, _ in rolls), "Present", "Sessions", "Rate"])
    for student in sorted(students.values(), key=lambda row: row["name"].casefold()):
        line = [words.get((session["id"], student["email"]), "Absent") for session, _ in rolls]
        _add(summary, [student["name"], student["email"], *line, line.count("Present"), len(line), line.count("Present") / len(line)])
        summary.cell(summary.max_row, summary.max_column).number_format = "0%"
    _finish(summary, [28, 34, *[17] * len(rolls), 10, 10, 8], "C2")

    _add(details, ["Session", "Student", "E-mail", "Status", "Reason", "Time", "Distance to the room, about (m)"])
    for session, roll in rolls:
        for row in roll:
            _add(details, [_local(session["opened_at"]), row["name"], row["email"], _word(row), REASONS.get(row["reason"], ""),
                           _local(row["at"]) if row["at"] else None, row["distance_m"]])
    _finish(details, [17, 28, 34, 12, 34, 17, 18], "A2")

    _add(days, ["Session", "Ended", "Present", "Present with the QR code", "Set present by the lecturer", "To check",
                "People counted on the photo", "Found by the detection", "Photo taken"])
    for session, roll in rolls:
        present = [row["reason"] for row in roll if row["status"] == "present"]
        _add(days, [_local(session["opened_at"]), _local(session["closed_at"]) if session["closed_at"] else None,
                    len(present), len(present) - present.count("lecturer"), present.count("lecturer"), sum(row["status"] == "review" for row in roll),
                    session["heads"], session["heads_found"], _local(session["heads_at"]) if session["heads_at"] else None])
    _finish(days, [17, 17, 10, 14, 16, 10, 18, 16, 17], "A2")

    questions = book.create_sheet("Polls")
    _add(questions, ["Session", "Question", "Answer", "Votes"])
    for session, _ in rolls:
        for poll in reversed(polls[session["id"]]):
            for option, votes in zip(poll["options"], poll["counts"]):
                _add(questions, [_local(session["opened_at"]), poll["question"], option, votes])
    _finish(questions, [17, 60, 40, 8], "A2")

    remarks = book.create_sheet("Comments")
    _add(remarks, ["Session", "Time", "Comment", "Answered"])
    for session, _ in rolls:
        for comment in comments[session["id"]]:
            _add(remarks, [_local(session["opened_at"]), _local(comment["at"]), comment["text"], "Yes" if comment["answered"] else ""])
    _finish(remarks, [17, 17, 90, 10], "A2")

    file = io.BytesIO()
    book.save(file)
    return file.getvalue()
