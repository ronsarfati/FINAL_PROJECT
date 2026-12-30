"""Questions asked during a session. Answers are anonymous: names are erased when the poll ends."""
from __future__ import annotations

import json
import sqlite3

from app.repositories.check_ins import IN_CLASS


class PollRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db

    def _read(self, row: sqlite3.Row) -> dict:
        options = json.loads(row["options"])
        if row["counts"] is not None:
            counts = json.loads(row["counts"])
        else:
            found = dict(self._db.execute("SELECT choice, COUNT(*) FROM votes WHERE poll_id = ? GROUP BY choice", (row["id"],)).fetchall())
            counts = [found.get(choice, 0) for choice in range(len(options))]
        return {"id": row["id"], "question": row["question"], "options": options, "counts": counts,
                "open": row["closed_at"] is None, "opened_at": row["opened_at"]}

    def add(self, session_id: int, question: str, options: list[str], now: float) -> bool:
        """False when the session has ended or another poll is open."""
        with self._db:
            return self._db.execute("INSERT OR IGNORE INTO polls (session_id, question, options, opened_at)"
                                    " SELECT id, ?, ?, ? FROM sessions WHERE id = ? AND closed_at IS NULL",
                                    (question, json.dumps(options), now, session_id)).rowcount == 1

    def of_session(self, session_id: int) -> list[dict]:
        """Newest first."""
        return [self._read(row) for row in self._db.execute("SELECT * FROM polls WHERE session_id = ? ORDER BY id DESC", (session_id,)).fetchall()]

    def close(self, session_id: int, now: float) -> None:
        """End the open poll of a session, if any."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")  # no vote may arrive between the count and the erasing
            row = self._db.execute("SELECT * FROM polls WHERE session_id = ? AND closed_at IS NULL", (session_id,)).fetchone()
            if row:
                self._db.execute("UPDATE polls SET closed_at = ?, counts = ? WHERE id = ?", (now, json.dumps(self._read(row)["counts"]), row["id"]))
                self._db.execute("DELETE FROM votes WHERE poll_id = ?", (row["id"],))

    def delete(self, session_id: int, poll_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM polls WHERE id = ? AND session_id = ? AND closed_at IS NOT NULL", (poll_id, session_id))

    def vote(self, poll_id: int, email: str, choice: int) -> bool:
        """One answer per student, which can change while the poll is open."""
        with self._db:
            return self._db.execute(
                "INSERT INTO votes SELECT p.id, k.email, ? FROM polls p JOIN check_ins k ON k.session_id = p.session_id"
                f" WHERE p.id = ? AND p.closed_at IS NULL AND k.email = ? AND {IN_CLASS} AND ? BETWEEN 0 AND json_array_length(p.options) - 1"
                " ON CONFLICT DO UPDATE SET choice = excluded.choice", (choice, poll_id, email, choice)).rowcount == 1

    def for_student(self, email: str) -> dict | None:
        """The class the student is in now, with its latest poll. Results are shown only once the poll has ended."""
        session = self._db.execute(
            "SELECT s.id, c.name FROM check_ins k JOIN sessions s ON s.id = k.session_id JOIN courses c ON c.id = s.course_id"
            f" WHERE k.email = ? AND s.closed_at IS NULL AND {IN_CLASS} ORDER BY k.at DESC LIMIT 1", (email,)).fetchone()
        if session is None:
            return None
        row = self._db.execute("SELECT * FROM polls WHERE session_id = ? ORDER BY id DESC LIMIT 1", (session["id"],)).fetchone()
        if row is None:
            return {"session": session["id"], "course": session["name"], "poll": None}
        poll = self._read(row)
        mine = self._db.execute("SELECT choice FROM votes WHERE poll_id = ? AND email = ?", (row["id"], email)).fetchone()
        return {"session": session["id"], "course": session["name"], "poll": {**poll, "counts": None if poll["open"] else poll["counts"], "choice": mine["choice"] if mine else None}}
