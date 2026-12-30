"""Who was seen in which session."""
from __future__ import annotations

import sqlite3

IN_CLASS = "k.status IN ('present', 'review')"  # someone refused for being far away takes no part in polls or comments


class CheckInRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db

    def get(self, session_id: int, email: str) -> sqlite3.Row | None:
        return self._db.execute("SELECT * FROM check_ins WHERE session_id = ? AND email = ?", (session_id, email)).fetchone()

    def device_used_by_other(self, session_id: int, email: str, device: str) -> bool:
        return self._db.execute("SELECT 1 FROM check_ins WHERE session_id = ? AND email <> ? AND device = ?",
                                (session_id, email, device)).fetchone() is not None

    def save(self, session: sqlite3.Row, email: str, status: str, reason: str, at: float,
             distance_m: int | None = None, device: str | None = None) -> None:
        """Write the latest result. A scan from outside stays visible even if the student is accepted later."""
        outside = (at, distance_m) if reason == "far" else (None, None)
        with self._db:
            self._db.execute(
                "INSERT INTO check_ins VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET"
                " status = excluded.status, reason = excluded.reason, at = excluded.at, distance_m = excluded.distance_m,"
                " device = COALESCE(excluded.device, device), outside_at = COALESCE(excluded.outside_at, outside_at),"
                " outside_m = COALESCE(excluded.outside_m, outside_m)",
                (session["id"], email, status, reason, at, distance_m, device, *outside))
            if status == "present":  # being accepted is what enrols a student who was not on the list
                self._db.execute("INSERT OR IGNORE INTO enrolments VALUES (?, ?, COALESCE((SELECT name FROM students WHERE login = ?), ?), 0)",
                                 (session["course_id"], email, email, email))

    def roll(self, session: sqlite3.Row) -> list[sqlite3.Row]:
        """Every student of the course, plus anyone who scanned; no status = not seen."""
        return self._db.execute(
            "SELECT p.email, COALESCE(e.name, st.name, p.email) AS name, k.status, k.reason, k.at, k.distance_m, k.outside_at, k.outside_m"
            " FROM (SELECT email FROM enrolments WHERE course_id = :course UNION SELECT email FROM check_ins WHERE session_id = :session) p"
            " LEFT JOIN enrolments e ON e.course_id = :course AND e.email = p.email"
            " LEFT JOIN students st ON st.login = p.email"
            " LEFT JOIN check_ins k ON k.session_id = :session AND k.email = p.email"
            " ORDER BY name", {"session": session["id"], "course": session["course_id"]}).fetchall()

    def present_count(self, session_id: int) -> int:
        return self._db.execute("SELECT COUNT(*) FROM check_ins WHERE session_id = ? AND status = 'present'", (session_id,)).fetchone()[0]

    def in_class_count(self, session_id: int) -> int:
        """Those who can answer a poll: present, or waiting for the lecturer's decision."""
        return self._db.execute(f"SELECT COUNT(*) FROM check_ins k WHERE session_id = ? AND {IN_CLASS}", (session_id,)).fetchone()[0]

    def of_student(self, email: str) -> list[sqlite3.Row]:
        return self._db.execute(
            "SELECT c.name AS course, s.opened_at, k.status FROM check_ins k JOIN sessions s ON s.id = k.session_id"
            " JOIN courses c ON c.id = s.course_id WHERE k.email = ? ORDER BY s.opened_at DESC LIMIT 20", (email,)).fetchall()
