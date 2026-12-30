"""One summary per session: a draft for the lecturer, then a text for the students of the course."""
from __future__ import annotations

import sqlite3

A_DAY = 10  # summaries written by the AI per lecturer in 24 hours: each one costs money
LONGEST_S = 15 * 60  # after that, the work was lost (the site restarted)


class SummaryRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db

    def get(self, session_id: int, now: float) -> sqlite3.Row | None:
        """state: writing | draft | published. A draft can be empty, with a problem to show."""
        with self._db:
            self._db.execute("UPDATE summaries SET state = 'draft', problem = 'The summary was interrupted. Try again.'"
                             " WHERE session_id = ? AND state = 'writing' AND changed_at < ?", (session_id, now - LONGEST_S))
        return self._db.execute("SELECT * FROM summaries WHERE session_id = ?", (session_id,)).fetchone()

    def begin(self, session_id: int, lecturer_id: int, now: float) -> str:
        """ok | busy (being written, or already published) | limit"""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")  # a double click must not pay twice
            if self._db.execute("SELECT 1 FROM summaries WHERE session_id = ? AND state <> 'draft'", (session_id,)).fetchone():
                return "busy"
            self._db.execute("DELETE FROM summary_uses WHERE at < ?", (now - 86400,))
            if self._db.execute("SELECT COUNT(*) FROM summary_uses WHERE lecturer_id = ?", (lecturer_id,)).fetchone()[0] >= A_DAY:
                return "limit"
            self._db.execute("INSERT INTO summary_uses VALUES (?, ?)", (lecturer_id, now))
            self._db.execute("INSERT INTO summaries (session_id, state, changed_at) VALUES (?, 'writing', ?)"
                             " ON CONFLICT DO UPDATE SET state = 'writing', problem = '', changed_at = excluded.changed_at", (session_id, now))
            return "ok"

    def finish(self, session_id: int, started_at: float, text: str, problem: str, now: float) -> None:
        """Keep the new draft, or the previous one with the problem. Too late = ignored."""
        with self._db:
            self._db.execute("UPDATE summaries SET state = 'draft', text = CASE WHEN :text = '' THEN text ELSE :text END, problem = :problem, changed_at = :now"
                             " WHERE session_id = :session AND state = 'writing' AND changed_at = :started",
                             {"text": text, "problem": problem, "now": now, "session": session_id, "started": started_at})

    def save(self, session_id: int, text: str, now: float) -> bool:
        """The lecturer's text. False while the AI is writing."""
        with self._db:
            return self._db.execute("INSERT INTO summaries (session_id, state, text, changed_at) VALUES (?, 'draft', ?, ?)"
                                    " ON CONFLICT DO UPDATE SET text = excluded.text, problem = '', changed_at = excluded.changed_at WHERE state <> 'writing'",
                                    (session_id, text, now)).rowcount == 1

    def publish(self, session_id: int, published: bool) -> None:
        with self._db:
            self._db.execute("UPDATE summaries SET state = ? WHERE session_id = ? AND state <> 'writing' AND text <> ''",
                             ("published" if published else "draft", session_id))

    def delete(self, session_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM summaries WHERE session_id = ? AND state <> 'writing'", (session_id,))

    def of_lecturer(self, lecturer_id: int) -> list[sqlite3.Row]:
        """Every session, newest first, with the state of its summary if there is one."""
        return self._db.execute("SELECT s.id, s.opened_at, c.name AS course, m.state, COALESCE(m.text, '') AS text FROM sessions s JOIN courses c ON c.id = s.course_id"
                                " LEFT JOIN summaries m ON m.session_id = s.id WHERE c.lecturer_id = ? ORDER BY s.opened_at DESC", (lecturer_id,)).fetchall()

    def for_student(self, email: str, session_id: int | None = None) -> list[sqlite3.Row]:
        """Published summaries of the student's courses, also for the classes they missed."""
        return self._db.execute("SELECT s.id, s.opened_at, c.name AS course, m.text FROM summaries m JOIN sessions s ON s.id = m.session_id JOIN courses c ON c.id = s.course_id"
                                " JOIN enrolments e ON e.course_id = c.id AND e.email = ? WHERE m.state = 'published' AND (? IS NULL OR s.id = ?)"
                                " ORDER BY s.opened_at DESC", (email, session_id, session_id)).fetchall()
