"""Courses and their class sessions. Every read by a lecturer names the lecturer: nobody sees another one's course."""
from __future__ import annotations

import json
import sqlite3


class CourseRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db

    def add(self, lecturer_id: int, name: str) -> int:
        with self._db:
            return self._db.execute("INSERT INTO courses (lecturer_id, name) VALUES (?, ?)", (lecturer_id, name)).lastrowid

    def of_lecturer(self, lecturer_id: int) -> list[sqlite3.Row]:
        return self._db.execute(
            "SELECT c.*, (SELECT COUNT(*) FROM enrolments e WHERE e.course_id = c.id) AS students,"
            " (SELECT id FROM sessions s WHERE s.course_id = c.id AND closed_at IS NULL) AS open_session"
            " FROM courses c WHERE lecturer_id = ? ORDER BY name", (lecturer_id,)).fetchall()

    def get(self, course_id: int, lecturer_id: int) -> sqlite3.Row | None:
        return self._db.execute("SELECT * FROM courses WHERE id = ? AND lecturer_id = ?", (course_id, lecturer_id)).fetchone()

    def set_location(self, course_id: int, check: bool, lat: float | None, lon: float | None) -> None:
        with self._db:
            self._db.execute("UPDATE courses SET check_location = ?, lat = ?, lon = ? WHERE id = ?", (check, lat, lon, course_id))

    def add_to_list(self, course_id: int, students: dict[str, str]) -> None:
        with self._db:
            self._db.executemany("INSERT INTO enrolments VALUES (?, ?, ?, 1) ON CONFLICT DO UPDATE SET name = excluded.name, listed = 1",
                                 [(course_id, email, name) for email, name in students.items()])

    def remove_from_list(self, course_id: int, email: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM enrolments WHERE course_id = ? AND email = ?", (course_id, email))

    def students(self, course_id: int) -> list[sqlite3.Row]:
        return self._db.execute("SELECT e.*, st.id IS NOT NULL AS has_account FROM enrolments e LEFT JOIN students st ON st.login = e.email"
                                " WHERE course_id = ? ORDER BY e.name", (course_id,)).fetchall()

    def accepts(self, course_id: int, email: str) -> bool:
        """Without an imported list, everybody; with one, only the students of the course."""
        return self._db.execute("SELECT NOT EXISTS (SELECT 1 FROM enrolments WHERE course_id = :c AND listed = 1)"
                                " OR EXISTS (SELECT 1 FROM enrolments WHERE course_id = :c AND email = :e)", {"c": course_id, "e": email}).fetchone()[0] == 1

    def open_session(self, course: sqlite3.Row, secret: str, now: float) -> int:
        """Open a session, or return the one already open (double click)."""
        zone = (course["lat"], course["lon"]) if course["check_location"] else (None, None)
        with self._db:
            self._db.execute("INSERT OR IGNORE INTO sessions (course_id, secret, opened_at, lat, lon) VALUES (?, ?, ?, ?, ?)",
                             (course["id"], secret, now, *zone))
        return self._db.execute("SELECT id FROM sessions WHERE course_id = ? AND closed_at IS NULL", (course["id"],)).fetchone()[0]

    def close_session(self, session_id: int, now: float) -> None:
        with self._db:
            self._db.execute("UPDATE sessions SET closed_at = ? WHERE id = ? AND closed_at IS NULL", (now, session_id))

    def save_photo(self, session_id: int, jpeg: bytes, frames: list[list[float]], now: float) -> None:
        """Keep the class photo with the faces found on it. A new photo replaces the previous one."""
        with self._db:
            self._db.execute("INSERT OR REPLACE INTO photos VALUES (?, ?, ?)", (session_id, jpeg, json.dumps(frames)))
            self._db.execute("UPDATE sessions SET heads = ?, heads_found = ?, heads_at = ? WHERE id = ?", (len(frames), len(frames), now, session_id))

    def correct_frames(self, session_id: int, frames: list[list[float]], taken_at: float) -> bool:
        """False when that photo was deleted or replaced in the meantime."""
        with self._db:
            changed = self._db.execute("UPDATE photos SET frames = ? WHERE session_id = ? AND ? = (SELECT heads_at FROM sessions WHERE id = session_id)",
                                       (json.dumps(frames), session_id, taken_at)).rowcount
            if changed:
                self._db.execute("UPDATE sessions SET heads = ? WHERE id = ?", (len(frames), session_id))
        return changed == 1

    def photo(self, session_id: int) -> sqlite3.Row | None:
        return self._db.execute("SELECT jpeg, frames FROM photos WHERE session_id = ?", (session_id,)).fetchone()

    def delete_photo(self, session_id: int) -> None:
        """The number of people stays."""
        with self._db:
            self._db.execute("DELETE FROM photos WHERE session_id = ?", (session_id,))
        self._db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()  # no copy left in the journal either

    def session(self, session_id: int, lecturer_id: int | None = None) -> sqlite3.Row | None:
        """With a lecturer: only if the course is theirs."""
        return self._db.execute(
            "SELECT s.*, c.name AS course, c.lecturer_id, EXISTS (SELECT 1 FROM photos p WHERE p.session_id = s.id) AS has_photo FROM sessions s JOIN courses c ON c.id = s.course_id"
            " WHERE s.id = ? AND (? IS NULL OR c.lecturer_id = ?)", (session_id, lecturer_id, lecturer_id)).fetchone()

    def sessions(self, course_id: int) -> list[sqlite3.Row]:
        return self._db.execute(
            "SELECT s.*, (SELECT COUNT(*) FROM check_ins k WHERE k.session_id = s.id AND k.status = 'present') AS present"
            " FROM sessions s WHERE course_id = ? ORDER BY opened_at DESC", (course_id,)).fetchall()
