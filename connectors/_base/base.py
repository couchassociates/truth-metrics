"""Shared connector interface.

Every ESP connector subclasses :class:`BaseConnector` and implements:

- ``CREDENTIAL_FIELDS`` — declaration of which credential fields the UI should
  render when a user creates a new connection.
- ``fetch_batch`` — either calls the ESP's API (when ``use_mock`` is False) or
  reads the bundled sample data (when ``use_mock`` is True), and returns a
  :class:`BatchPayload`.

The base class handles database insertion, recipient hashing, and batch
bookkeeping so each connector is just (API → canonical shape) translation.

Connectors should raise :class:`ConnectorConfigError` when credentials are
missing or malformed (the user can fix this on the connection page) and
:class:`ConnectorRuntimeError` when an upstream API misbehaves (network failure,
auth rejection, sync timeout, etc.). The web layer catches both and renders a
user-readable message rather than a stack-trace 500 page.
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Iterable


class ConnectorError(Exception):
    """Base class for connector-raised, user-actionable errors."""


class ConnectorConfigError(ConnectorError):
    """Credentials are missing or malformed — user can fix on the connection page."""


class ConnectorRuntimeError(ConnectorError):
    """Upstream API misbehaved — network, auth rejection, sync timeout, etc."""


# --- Schema of credential-field declarations rendered in the UI ---------------

@dataclass(frozen=True)
class CredentialField:
    name: str                 # DB key (e.g. "site_name")
    label: str                # Human label (e.g. "Eloqua Site Name")
    input_type: str = "text"  # "text" | "password" | "url"
    required: bool = True
    placeholder: str = ""
    help_text: str = ""


# --- Canonical shape a connector returns from a pull --------------------------

@dataclass
class CampaignRecord:
    """Normalized campaign record, source-agnostic."""
    source_campaign_id: str
    name: str | None = None
    subject_line: str | None = None
    send_timestamp: str | None = None  # ISO8601 UTC


@dataclass
class SendRecord:
    """Normalized delivery record, one per recipient-per-campaign."""
    source_campaign_id: str
    recipient_email: str  # Raw; hashed before persistence.
    delivered_at: str | None = None  # ISO8601 UTC


@dataclass
class EventRecord:
    """Normalized open or click event."""
    source_campaign_id: str
    recipient_email: str  # Raw; hashed before persistence.
    event_type: str  # 'open' | 'click'
    event_timestamp: str  # ISO8601 UTC
    user_agent: str | None = None
    ip_address: str | None = None
    link_url: str | None = None  # Only populated on clicks.


@dataclass
class BatchPayload:
    """What a connector returns from fetch_batch()."""
    campaigns: list[CampaignRecord] = field(default_factory=list)
    sends: list[SendRecord] = field(default_factory=list)
    events: list[EventRecord] = field(default_factory=list)
    period_start: str | None = None
    period_end: str | None = None
    notes: str | None = None


# --- Base connector -----------------------------------------------------------

class BaseConnector(ABC):
    """Abstract base class for an ESP connector.

    Subclasses must set:

    - ``SOURCE_SYSTEM``: short key matching the connector directory (e.g. "eloqua").
    - ``LABEL``: human-readable label rendered in the UI.
    - ``CREDENTIAL_FIELDS``: list of :class:`CredentialField` declarations.
    """
    SOURCE_SYSTEM: str = ""
    LABEL: str = ""
    CREDENTIAL_FIELDS: list[CredentialField] = []

    def __init__(self, credentials: dict | None = None, use_mock: bool = False) -> None:
        self.credentials = credentials or {}
        self.use_mock = use_mock

    # Subclass implements this. Should return a populated BatchPayload.
    @abstractmethod
    def fetch_batch(self) -> BatchPayload:
        """Fetch a batch of data. Calls live API unless ``use_mock`` is True."""

    # Called by the web app; persists the fetched batch to SQLite.
    def ingest(self, conn: sqlite3.Connection, connection_id: int | None = None) -> int:
        """Fetch a batch and insert it into the database. Returns ``batch_id``."""
        payload = self.fetch_batch()
        salt = secrets.token_hex(16)

        now = datetime.now(timezone.utc).isoformat()
        total = len(payload.campaigns) + len(payload.sends) + len(payload.events)

        cursor = conn.execute(
            """
            INSERT INTO batches
                (source_system, connection_id, ingested_at,
                 period_start, period_end, record_count, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                self.SOURCE_SYSTEM,
                connection_id,
                now,
                payload.period_start,
                payload.period_end,
                total,
                payload.notes,
            ),
        )
        batch_id = cursor.lastrowid

        # Campaigns
        for c in payload.campaigns:
            conn.execute(
                """
                INSERT OR IGNORE INTO campaigns
                    (batch_id, source_campaign_id, name, subject_line, send_timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
                (batch_id, c.source_campaign_id, c.name, c.subject_line, c.send_timestamp),
            )

        # Sends
        for s in payload.sends:
            conn.execute(
                """
                INSERT INTO sends
                    (batch_id, source_campaign_id, recipient_hash, delivered_at)
                VALUES (?, ?, ?, ?)
                """,
                (
                    batch_id,
                    s.source_campaign_id,
                    _hash_recipient(s.recipient_email, salt),
                    s.delivered_at,
                ),
            )

        # Events
        for e in payload.events:
            conn.execute(
                """
                INSERT INTO events
                    (batch_id, source_campaign_id, recipient_hash,
                     event_type, event_timestamp, user_agent, ip_address, link_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    e.source_campaign_id,
                    _hash_recipient(e.recipient_email, salt),
                    e.event_type,
                    e.event_timestamp,
                    e.user_agent,
                    e.ip_address,
                    e.link_url,
                ),
            )

        conn.commit()
        return batch_id


def _hash_recipient(email: str, salt: str) -> str:
    """SHA-256 of ``lowercased-email + salt``.

    Raw emails are never persisted. The salt is per-batch and per-ingestion-run,
    generated fresh each time. This means the same email hashes to different
    values across batches — so recipient-level cross-batch analysis requires
    the user to replay with a stable salt later. Intentional tradeoff: privacy
    by default over cross-batch recipient join.
    """
    normalized = (email or "").strip().lower().encode("utf-8")
    return hashlib.sha256(normalized + salt.encode("utf-8")).hexdigest()


def read_mock_file(connector_dir: str, filename: str) -> str:
    """Helper for connectors: read a mock-data file from their ``mock/`` folder."""
    from pathlib import Path
    path = Path(connector_dir) / "mock" / filename
    return path.read_text(encoding="utf-8")
