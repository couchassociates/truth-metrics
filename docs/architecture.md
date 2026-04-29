# Architecture

## One-sentence summary

A local Flask app reads event-level email activity from ESPs via connector plugins, normalizes it into a single canonical schema stored in SQLite, and renders a dashboard that reports open rate, click-through rate, and click-to-open rate per batch and per campaign.

## Components

```
┌─────────────────────────────────────────────────────────────────────┐
│                     Email Engagement Analyzer                        │
│                                                                      │
│   ┌──────────┐     ┌──────────────┐     ┌────────────────────────┐   │
│   │ start.   │ ─▶  │ Flask server │ ─▶  │ Dashboard (Jinja2 HTML) │   │
│   │ bat/sh   │     │ port 5858    │     │ tables, no JS frameworks │   │
│   └──────────┘     └──────────────┘     └────────────────────────┘   │
│         │                  │                       │                  │
│         │                  ▼                       │                  │
│         │          ┌──────────────┐                │                  │
│         │          │ Connectors   │                │                  │
│         │          │  ┌────────┐  │                │                  │
│         │          │  │ Eloqua │  │                │                  │
│         │          │  │ Marketo│  │  ────────── HTTPS ──▶ ESP APIs    │
│         │          │  │ Mailchp│  │                 or ◀── mock data  │
│         │          │  └────────┘  │                │                  │
│         │          └──────────────┘                │                  │
│         │                  │                       │                  │
│         ▼                  ▼                       │                  │
│   ┌────────────────────────────────────────────────┘                  │
│   │                                                                   │
│   │  SQLite                                                           │
│   │  ┌─────────────────────────┐  ┌─────────────────────┐            │
│   │  │ data/working.db         │  │ app/db/template.db  │            │
│   │  │ — gitignored            │  │ — committed, schema │            │
│   │  │ — credentials +          │  │   only              │            │
│   │  │   ingested data          │  │                     │            │
│   │  └─────────────────────────┘  └─────────────────────┘            │
│   │                                                                   │
│   └───────────────────────────────────────────────────────────────── │
└─────────────────────────────────────────────────────────────────────┘
```

## Request flow — user adds a connection and runs a pull

1. User clicks **Connections → Add Eloqua connection** in the dashboard.
2. `/connections/new/eloqua` renders a form populated from `EloquaConnector.CREDENTIAL_FIELDS`.
3. User submits. `/connections` (POST) persists a row in `connections` table.
4. User clicks **Pull data**. `/connections/<id>/pull` POSTs.
5. Server loads the credentials, instantiates `EloquaConnector(credentials=..., use_mock=...)`, and calls `connector.ingest(db_conn, connection_id=...)`.
6. `ingest()` calls `fetch_batch()`, which either hits the live API or reads the connector's `mock/` fixtures.
7. `ingest()` inserts a `batches` row, then inserts campaign / send / event rows with recipient emails hashed via SHA-256 + per-batch salt.
8. Server redirects to `/batches/<new_batch_id>` for review.

## Two-database split

| File | Purpose | In git? |
| --- | --- | --- |
| `app/db/schema.sql` | Source of truth for schema. | Yes |
| `app/db/template.db` | Pre-built empty DB matching schema.sql. Rebuilt by `scripts/build_template_db.py`. | Yes |
| `data/working.db` | Runtime DB with user's credentials + ingested data. Copied from template.db on first run. | **No** — gitignored |

Reset the tool's state by deleting `data/working.db` and re-running `start.bat`/`start.sh`.

## Out of scope for v1

- Cross-batch recipient joins (the per-batch salt intentionally makes this hard; revisit with a stable salt if cross-batch aggregation becomes a v2 feature).
- Non-human-interaction filtering or three-class classification. This app reports what the ESP reported. Truth-metric computation is a separate, downstream concern.
- Multi-user access control. The app has no authentication; it binds to `127.0.0.1` and is intended for a single operator on a single machine.
- Hosted / cloud deployment. Everything is local.
