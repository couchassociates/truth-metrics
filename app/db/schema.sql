-- Email Engagement Analyzer — canonical schema v1
-- Source of truth for the SQLite data model.
-- template.db is built from this file by scripts/build_template_db.py.
-- working.db is created by copying template.db on first startup.

PRAGMA foreign_keys = ON;

-- -----------------------------------------------------------------------------
-- batches: one row per connector run. Groups every record pulled in a single
-- data-fetch operation from a given source system, bounded by the period
-- covered.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS batches (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    source_system       TEXT    NOT NULL,   -- 'eloqua' | 'marketo' | 'mailchimp' | ...
    connection_id       INTEGER          REFERENCES connections(id) ON DELETE SET NULL,
    ingested_at         TEXT    NOT NULL,   -- ISO8601 UTC
    period_start        TEXT,               -- ISO8601 UTC; earliest event in batch
    period_end          TEXT,               -- ISO8601 UTC; latest event in batch
    record_count        INTEGER NOT NULL DEFAULT 0,
    notes               TEXT,
    CONSTRAINT batches_source_system_check CHECK (source_system <> '')
);
CREATE INDEX IF NOT EXISTS idx_batches_source_system ON batches(source_system);
CREATE INDEX IF NOT EXISTS idx_batches_ingested_at  ON batches(ingested_at);

-- -----------------------------------------------------------------------------
-- campaigns: one row per distinct campaign (send) seen in a batch.
-- The same campaign appearing in two batches has two rows (one per batch) —
-- batches are the unit of ingestion and are never merged.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS campaigns (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id            INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    source_campaign_id  TEXT    NOT NULL,   -- the ESP's identifier
    name                TEXT,
    subject_line        TEXT,
    send_timestamp      TEXT,               -- ISO8601 UTC
    UNIQUE(batch_id, source_campaign_id)
);
CREATE INDEX IF NOT EXISTS idx_campaigns_batch ON campaigns(batch_id);

-- -----------------------------------------------------------------------------
-- sends: one row per recipient-per-campaign (with delivery outcome).
-- Recipient identity is stored only as a SHA-256 hash of the lowercased email
-- concatenated with a per-batch salt. Raw emails are never persisted.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS sends (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id            INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    source_campaign_id  TEXT    NOT NULL,
    recipient_hash      TEXT    NOT NULL,
    delivered_at        TEXT                -- ISO8601 UTC; null if not delivered
);
CREATE INDEX IF NOT EXISTS idx_sends_batch_campaign ON sends(batch_id, source_campaign_id);
CREATE INDEX IF NOT EXISTS idx_sends_recipient      ON sends(batch_id, recipient_hash);

-- -----------------------------------------------------------------------------
-- events: one row per open or click event.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id            INTEGER NOT NULL REFERENCES batches(id) ON DELETE CASCADE,
    source_campaign_id  TEXT    NOT NULL,
    recipient_hash      TEXT    NOT NULL,
    event_type          TEXT    NOT NULL,   -- 'open' | 'click'
    event_timestamp     TEXT    NOT NULL,   -- ISO8601 UTC
    user_agent          TEXT,
    ip_address          TEXT,
    link_url            TEXT,               -- null on opens; set on clicks
    CONSTRAINT events_event_type_check CHECK (event_type IN ('open', 'click'))
);
CREATE INDEX IF NOT EXISTS idx_events_batch_campaign ON events(batch_id, source_campaign_id);
CREATE INDEX IF NOT EXISTS idx_events_recipient      ON events(batch_id, recipient_hash);
CREATE INDEX IF NOT EXISTS idx_events_timestamp      ON events(event_timestamp);
CREATE INDEX IF NOT EXISTS idx_events_type           ON events(event_type);

-- -----------------------------------------------------------------------------
-- connections: user-configured ESP API credentials.
-- Stored only in working.db. Plaintext JSON; working.db is gitignored.
-- For shared/multi-user deployments, wrap with OS-level filesystem encryption.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS connections (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    source_system       TEXT    NOT NULL,
    display_name        TEXT    NOT NULL,
    credentials_json    TEXT    NOT NULL,   -- connector-specific JSON blob
    use_mock            INTEGER NOT NULL DEFAULT 0,  -- 1 = use connector's mock data, skip live API
    created_at          TEXT    NOT NULL,
    last_used_at        TEXT,
    UNIQUE(source_system, display_name)
);

-- -----------------------------------------------------------------------------
-- schema_version: for future migrations.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS schema_version (
    version             INTEGER PRIMARY KEY,
    applied_at          TEXT    NOT NULL
);
INSERT OR IGNORE INTO schema_version (version, applied_at)
VALUES (1, datetime('now'));
