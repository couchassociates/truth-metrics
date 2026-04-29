# Data model

## Tables

All tables live in `app/db/schema.sql`. This page summarizes them; `schema.sql` is authoritative.

### `batches`

One row per connector run. A batch is the unit of ingestion; every row in `campaigns`, `sends`, and `events` belongs to exactly one batch.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER PK | Autoincrement. |
| `source_system` | TEXT | `'eloqua'`, `'marketo'`, `'mailchimp'`, etc. |
| `connection_id` | INTEGER FK | References `connections(id)`. Nullable if the connection is later deleted. |
| `ingested_at` | TEXT (ISO8601 UTC) | When the pull ran. |
| `period_start` | TEXT (ISO8601 UTC) | Earliest event timestamp in the batch. |
| `period_end` | TEXT (ISO8601 UTC) | Latest event timestamp in the batch. |
| `record_count` | INTEGER | Total campaigns + sends + events ingested. |
| `notes` | TEXT | Connector-supplied notes (e.g. "mock data"). |

### `campaigns`

One row per campaign (send) seen in a batch. The same campaign appearing in two batches has two rows — batches are never merged.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER PK | Autoincrement. |
| `batch_id` | INTEGER FK | References `batches(id)`. |
| `source_campaign_id` | TEXT | The ESP's own campaign identifier. |
| `name` | TEXT | Campaign name. |
| `subject_line` | TEXT | Subject line. |
| `send_timestamp` | TEXT (ISO8601 UTC) | When the campaign was sent. |

Unique constraint: `(batch_id, source_campaign_id)`.

### `sends`

One row per recipient-per-campaign.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER PK | |
| `batch_id` | INTEGER FK | |
| `source_campaign_id` | TEXT | Matches `campaigns.source_campaign_id`. |
| `recipient_hash` | TEXT | SHA-256 of lowercased email + per-batch salt. |
| `delivered_at` | TEXT (ISO8601 UTC) | Nullable; null if send hasn't completed. |

### `events`

One row per open or click event.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER PK | |
| `batch_id` | INTEGER FK | |
| `source_campaign_id` | TEXT | |
| `recipient_hash` | TEXT | |
| `event_type` | TEXT | `'open'` or `'click'` (CHECK constraint). |
| `event_timestamp` | TEXT (ISO8601 UTC) | |
| `user_agent` | TEXT | Optional; strongly preferred for later NHI analysis. |
| `ip_address` | TEXT | Optional. |
| `link_url` | TEXT | Null on opens; the clicked URL on clicks. |

### `connections`

User-configured ESP credentials. Never appears in `template.db` — only in `working.db`.

| Column | Type | Notes |
| --- | --- | --- |
| `id` | INTEGER PK | |
| `source_system` | TEXT | Matches a registered connector key. |
| `display_name` | TEXT | Human label. |
| `credentials_json` | TEXT | Plaintext JSON, connector-specific shape. |
| `use_mock` | INTEGER (0/1) | If 1, `fetch_batch()` reads connector fixtures instead of the live API. |
| `created_at` | TEXT (ISO8601 UTC) | |
| `last_used_at` | TEXT (ISO8601 UTC) | Updated after each pull. |

### `schema_version`

Single-row table recording the schema version for future migrations. v1 = 1.

## Recipient hashing

Recipients are stored as `SHA-256(lowercase_email + batch_salt)`. The salt is per-batch and generated fresh on each ingestion run. Implications:

- Raw email addresses are never persisted.
- **The same email hashes to different values across batches** — cross-batch recipient joining is intentionally not supported in v1. If a v2 requirement calls for it, introduce a persistent per-connection salt and migrate the schema.

## Metric expressions

The dashboard's rates come straight from SQL:

```sql
-- Batch-level sends / opens / clicks
SELECT COUNT(DISTINCT recipient_hash) FROM sends  WHERE batch_id = :id;
SELECT COUNT(DISTINCT recipient_hash) FROM events WHERE batch_id = :id AND event_type = 'open';
SELECT COUNT(DISTINCT recipient_hash) FROM events WHERE batch_id = :id AND event_type = 'click';
```

Rates:

- `open_rate = unique_opens / sends`
- `click_through_rate = unique_clicks / sends`
- `click_to_open_rate = unique_clicks / unique_opens`

All rates are computed on *unique* recipient counts (industry convention). Raw event counts are queryable but not the default surface.
