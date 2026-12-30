"""SQLite connection, one per request."""
from __future__ import annotations

import sqlite3
from pathlib import Path


def connect(path: str) -> sqlite3.Connection:
    connection = sqlite3.connect(path, timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA secure_delete = ON")  # a deleted photo is overwritten, not only forgotten
    return connection


def create_tables(path: str) -> None:
    connection = connect(path)
    connection.execute("PRAGMA journal_mode = WAL")  # a class can scan while the lecturer reads the list
    connection.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
    known = {row["name"] for row in connection.execute("PRAGMA table_info(sessions)")}
    for column in ("heads INTEGER", "heads_found INTEGER", "heads_at REAL"):  # databases made before the class photo
        if column.split()[0] not in known:
            connection.execute(f"ALTER TABLE sessions ADD COLUMN {column}")
    connection.close()
