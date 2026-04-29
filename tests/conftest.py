"""Shared pytest fixtures."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest


# Make the project root importable for tests (so ``from app import ...`` works).
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))


@pytest.fixture
def in_memory_db() -> sqlite3.Connection:
    """A fresh in-memory SQLite connection, initialized from schema.sql."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    schema = (REPO_ROOT / "app" / "db" / "schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema)
    conn.commit()
    yield conn
    conn.close()


def _insert_batch(conn: sqlite3.Connection, source_system: str = "test") -> int:
    cursor = conn.execute(
        """
        INSERT INTO batches (source_system, ingested_at, record_count)
        VALUES (?, '2026-04-23T00:00:00Z', 0)
        """,
        (source_system,),
    )
    return cursor.lastrowid


@pytest.fixture
def seeded_batch(in_memory_db: sqlite3.Connection) -> tuple[sqlite3.Connection, int]:
    """A batch with 10 sends, 6 unique opens, 3 unique clicks.

    Used to check the metric math.
    """
    conn = in_memory_db
    batch_id = _insert_batch(conn)
    campaign = "camp-1"

    # 10 sends
    for i in range(10):
        conn.execute(
            """
            INSERT INTO sends (batch_id, source_campaign_id, recipient_hash, delivered_at)
            VALUES (?, ?, ?, ?)
            """,
            (batch_id, campaign, f"recipient-{i:02d}", "2026-04-23T10:00:00Z"),
        )

    # 6 unique opens (one opener opens twice — should still be 6 unique)
    openers = [f"recipient-{i:02d}" for i in range(6)]
    for hsh in openers:
        conn.execute(
            """
            INSERT INTO events (batch_id, source_campaign_id, recipient_hash,
                                event_type, event_timestamp)
            VALUES (?, ?, ?, 'open', '2026-04-23T10:05:00Z')
            """,
            (batch_id, campaign, hsh),
        )
    # Duplicate open — should not change unique count
    conn.execute(
        """
        INSERT INTO events (batch_id, source_campaign_id, recipient_hash,
                            event_type, event_timestamp)
        VALUES (?, ?, ?, 'open', '2026-04-23T10:06:00Z')
        """,
        (batch_id, campaign, openers[0]),
    )

    # 3 unique clicks
    clickers = [f"recipient-{i:02d}" for i in range(3)]
    for hsh in clickers:
        conn.execute(
            """
            INSERT INTO events (batch_id, source_campaign_id, recipient_hash,
                                event_type, event_timestamp, link_url)
            VALUES (?, ?, ?, 'click', '2026-04-23T10:07:00Z', 'https://example.com/')
            """,
            (batch_id, campaign, hsh),
        )

    conn.commit()
    return conn, batch_id
