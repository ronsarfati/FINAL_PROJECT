"""Lecturer and student accounts."""
from __future__ import annotations

import sqlite3

TABLES = {"lecturer": "lecturers", "student": "students"}


class AccountRepository:
    def __init__(self, db: sqlite3.Connection) -> None:
        self._db = db

    def add(self, role: str, name: str, login: str, password_hash: str) -> int | None:
        """The new id, or None when the login is taken."""
        try:
            with self._db:
                return self._db.execute(f"INSERT INTO {TABLES[role]} (name, login, password_hash) VALUES (?, ?, ?)",
                                        (name, login, password_hash)).lastrowid
        except sqlite3.IntegrityError:
            return None

    def by_login(self, role: str, login: str) -> sqlite3.Row | None:
        return self._db.execute(f"SELECT * FROM {TABLES[role]} WHERE login = ?", (login,)).fetchone()

    def by_id(self, role: str, account_id: int) -> sqlite3.Row | None:
        return self._db.execute(f"SELECT * FROM {TABLES[role]} WHERE id = ?", (account_id,)).fetchone()

    def delete(self, role: str, login: str) -> bool:
        with self._db:
            return self._db.execute(f"DELETE FROM {TABLES[role]} WHERE login = ?", (login,)).rowcount > 0

    def failures_since(self, who: str, since: float) -> int:
        return self._db.execute("SELECT COUNT(*) FROM login_failures WHERE who = ? AND at > ?", (who, since)).fetchone()[0]

    def add_failure(self, who: str, at: float, forget_before: float) -> None:
        with self._db:
            self._db.execute("DELETE FROM login_failures WHERE at <= ?", (forget_before,))
            self._db.execute("INSERT INTO login_failures (who, at) VALUES (?, ?)", (who, at))

    def clear_failures(self, who: str) -> None:
        with self._db:
            self._db.execute("DELETE FROM login_failures WHERE who = ?", (who,))
