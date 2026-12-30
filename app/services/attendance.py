"""Check-in rules: animated code first, then location, then "one phone, one student"."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from app.repositories.check_ins import CheckInRepository
from app.repositories.courses import CourseRepository
from app.services.animated_code import AnimatedCode
from app.services.location import Position, judge

PERIOD_MS = 500


def code_of(session: sqlite3.Row) -> AnimatedCode:
    return AnimatedCode(session["secret"], PERIOD_MS)


@dataclass(frozen=True)
class Outcome:
    status: str  # present | review | refused | retry (nothing was recorded)
    reason: str


class AttendanceService:
    def __init__(self, courses: CourseRepository, check_ins: CheckInRepository, now: float) -> None:
        self._courses = courses
        self._check_ins = check_ins
        self._now = now

    def check_in(self, session_id: int, email: str, device: str, codes: list[str], phone: Position | None,
                 denied: bool = False) -> Outcome:
        session = self._courses.session(session_id)
        if session is None or session["closed_at"] is not None:
            return Outcome("retry", "closed")
        verdict = code_of(session).verify(codes, self._now * 1000)
        if not verdict.accepted:
            return Outcome("retry", verdict.reason)

        before = self._check_ins.get(session_id, email)
        if before and (before["status"] == "present" or before["reason"] == "lecturer"):
            return Outcome(before["status"], before["reason"])  # a new scan never undoes a presence or a lecturer's decision

        room = None if session["lat"] is None else Position(session["lat"], session["lon"])
        status, reason, distance = judge(room, phone)
        if reason == "no_position" and denied:  # tells the lecturer it was a choice, not a weak signal
            reason = "denied"
        if status == "present" and not self._courses.accepts(session["course_id"], email):
            status, reason = "review", "not_listed"
        if status == "present" and self._check_ins.device_used_by_other(session_id, email, device):
            status, reason = "review", "same_phone"
        self._check_ins.save(session, email, status, reason, self._now, distance, device)
        return Outcome(status, reason)

    def decide(self, session: sqlite3.Row, email: str, present: bool) -> bool:
        """The lecturer has the last word. False when the student is not on this list."""
        if all(row["email"] != email for row in self._check_ins.roll(session)):
            return False
        self._check_ins.save(session, email, "present" if present else "refused", "lecturer", self._now)
        return True
