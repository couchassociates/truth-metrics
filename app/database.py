"""SQLite connection helper.

The working database lives at ``data/working.db`` (repo root / data / working.db).
This module centralizes connection handling and keeps route handlers free of
database plumbing.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterator

from flask import g


REPO_ROOT = Path(__file__).resolve().parent.parent
WORKING_DB_PATH = REPO_ROOT / "data" / "working.db"


def get_connection() -> sqlite3.Connection:
    """Return a per-request SQLite connection.

    Flask's ``g`` object holds one connection per request. The connection is
    closed in :func:`close_connection`, which the app registers as a teardown
    handler.
    """
    if "db" not in g:
        if not WORKING_DB_PATH.exists():
            raise RuntimeError(
                f"Working database not found at {WORKING_DB_PATH}. "
                "Run start.bat / start.sh — it copies template.db into place on first run."
            )
        conn = sqlite3.connect(WORKING_DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_connection(_exc: BaseException | None = None) -> None:
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query(sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
    conn = get_connection()
    return conn.execute(sql, params).fetchall()


def query_one(sql: str, params: tuple | dict = ()) -> sqlite3.Row | None:
    conn = get_connection()
    return conn.execute(sql, params).fetchone()


def execute(sql: str, params: tuple | dict = ()) -> sqlite3.Cursor:
    conn = get_connection()
    cursor = conn.execute(sql, params)
    conn.commit()
    return cursor


def executemany(sql: str, params_seq: Iterator[tuple] | list[tuple]) -> None:
    conn = get_connection()
    conn.executemany(sql, params_seq)
    conn.commit()
