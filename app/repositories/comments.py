"""Anonymous remarks of the students during a session. The author is never given to the web pages."""
from __future__ import annotations

import sqlite3

from app.repositories.check_ins import IN_CLASS

PAUSE_S = 10  # between two comments of one student
MOST = 30  # per student and session


class CommentRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db

    def add(self, session_id: int, email: str, text: str, now: float) -> str:
        """sent | wait (too soon, or too many) | closed (not in this class, or the session has ended)"""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")  # two taps at once must not pass the limit together
            if not self._db.execute("SELECT 1 FROM check_ins k JOIN sessions s ON s.id = k.session_id"
                                    f" WHERE s.id = ? AND s.closed_at IS NULL AND k.email = ? AND {IN_CLASS}", (session_id, email)).fetchone():
                return "closed"
            count, last = self._db.execute("SELECT COUNT(*), MAX(at) FROM comments WHERE session_id = ? AND email = ?", (session_id, email)).fetchone()
            if count >= MOST or (count and now - last < PAUSE_S):
                return "wait"
            self._db.execute("INSERT INTO comments (session_id, text, at, email) VALUES (?, ?, ?, ?)", (session_id, text, now, email))
            return "sent"

    def of_session(self, session_id: int) -> list[sqlite3.Row]:
        """Oldest first: a new comment never moves the others."""
        return self._db.execute("SELECT id, text, at, answered FROM comments WHERE session_id = ? ORDER BY id", (session_id,)).fetchall()

    def waiting(self, session_id: int) -> int:
        return self._db.execute("SELECT COUNT(*) FROM comments WHERE session_id = ? AND answered = 0", (session_id,)).fetchone()[0]

    def set_answered(self, session_id: int, comment_id: int, answered: bool) -> None:
        with self._db:
            self._db.execute("UPDATE comments SET answered = ? WHERE id = ? AND session_id = ?", (answered, comment_id, session_id))

    def delete(self, session_id: int, comment_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM comments WHERE id = ? AND session_id = ?", (comment_id, session_id))

    def forget_authors(self, session_id: int) -> None:
        with self._db:
            self._db.execute("UPDATE comments SET email = NULL WHERE session_id = ?", (session_id,))
