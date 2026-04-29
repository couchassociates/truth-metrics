"""Reported engagement metrics.

All computations use unique recipient counts, which matches the industry
convention for ``unique open rate`` / ``unique click-through rate``. Raw event
counts (a single recipient opening twice) are available in the database but
are not the default surface for the dashboard.

These functions accept a :class:`sqlite3.Connection` so they can be used from
Flask routes, tests, and ad-hoc scripts without depending on Flask's ``g``.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class EngagementSummary:
    """Counts and rates for one logical unit (a batch or a campaign)."""
    sends: int
    unique_opens: int
    unique_clicks: int

    @property
    def open_rate(self) -> float | None:
        if self.sends == 0:
            return None
        return self.unique_opens / self.sends

    @property
    def click_through_rate(self) -> float | None:
        if self.sends == 0:
            return None
        return self.unique_clicks / self.sends

    @property
    def click_to_open_rate(self) -> float | None:
        if self.unique_opens == 0:
            return None
        return self.unique_clicks / self.unique_opens

    def as_dict(self) -> dict:
        return {
            "sends": self.sends,
            "unique_opens": self.unique_opens,
            "unique_clicks": self.unique_clicks,
            "open_rate": self.open_rate,
            "click_through_rate": self.click_through_rate,
            "click_to_open_rate": self.click_to_open_rate,
        }


def _fetchval(conn: sqlite3.Connection, sql: str, params: tuple) -> int:
    row = conn.execute(sql, params).fetchone()
    if row is None:
        return 0
    value = row[0]
    return int(value) if value is not None else 0


def batch_summary(conn: sqlite3.Connection, batch_id: int) -> EngagementSummary:
    """Aggregate engagement metrics for an entire batch."""
    sends = _fetchval(
        conn,
        "SELECT COUNT(DISTINCT recipient_hash) FROM sends WHERE batch_id = ?",
        (batch_id,),
    )
    opens = _fetchval(
        conn,
        """
        SELECT COUNT(DISTINCT recipient_hash)
          FROM events
         WHERE batch_id = ? AND event_type = 'open'
        """,
        (batch_id,),
    )
    clicks = _fetchval(
        conn,
        """
        SELECT COUNT(DISTINCT recipient_hash)
          FROM events
         WHERE batch_id = ? AND event_type = 'click'
        """,
        (batch_id,),
    )
    return EngagementSummary(sends=sends, unique_opens=opens, unique_clicks=clicks)


def campaign_summary(
    conn: sqlite3.Connection, batch_id: int, source_campaign_id: str
) -> EngagementSummary:
    """Aggregate engagement metrics for one campaign in one batch."""
    sends = _fetchval(
        conn,
        """
        SELECT COUNT(DISTINCT recipient_hash)
          FROM sends
         WHERE batch_id = ? AND source_campaign_id = ?
        """,
        (batch_id, source_campaign_id),
    )
    opens = _fetchval(
        conn,
        """
        SELECT COUNT(DISTINCT recipient_hash)
          FROM events
         WHERE batch_id = ?
           AND source_campaign_id = ?
           AND event_type = 'open'
        """,
        (batch_id, source_campaign_id),
    )
    clicks = _fetchval(
        conn,
        """
        SELECT COUNT(DISTINCT recipient_hash)
          FROM events
         WHERE batch_id = ?
           AND source_campaign_id = ?
           AND event_type = 'click'
        """,
        (batch_id, source_campaign_id),
    )
    return EngagementSummary(sends=sends, unique_opens=opens, unique_clicks=clicks)


def format_rate(rate: float | None) -> str:
    """Human-friendly percentage formatter for templates."""
    if rate is None:
        return "—"
    return f"{rate * 100:.2f}%"
