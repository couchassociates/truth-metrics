# Standardized connector data format

Every connector must return data in this shape. ESP-specific differences are handled inside the connector; the rest of the application only sees the canonical form.

## BatchPayload

Defined in `connectors/_base/base.py`.

```python
@dataclass
class BatchPayload:
    campaigns:    list[CampaignRecord]
    sends:        list[SendRecord]
    events:       list[EventRecord]
    period_start: str | None   # ISO8601 UTC
    period_end:   str | None   # ISO8601 UTC
    notes:        str | None
```

## CampaignRecord

```python
@dataclass
class CampaignRecord:
    source_campaign_id: str           # ESP's identifier, as a string
    name:               str | None
    subject_line:       str | None
    send_timestamp:     str | None    # ISO8601 UTC
```

## SendRecord

```python
@dataclass
class SendRecord:
    source_campaign_id: str
    recipient_email:    str           # Raw email; hashed on insert.
    delivered_at:       str | None    # ISO8601 UTC
```

## EventRecord

```python
@dataclass
class EventRecord:
    source_campaign_id: str
    recipient_email:    str
    event_type:         str           # 'open' | 'click'
    event_timestamp:    str           # ISO8601 UTC
    user_agent:         str | None
    ip_address:         str | None
    link_url:           str | None    # Only populated on clicks.
```

## Conventions

- **All timestamps are ISO8601 in UTC.** Connectors are responsible for converting from the ESP's native timezone if needed.
- **Emails are raw in the payload, hashed on insert.** Connectors don't hash; the `ingest()` method in `BaseConnector` does. This keeps connector code simple and ensures hashing is consistent across connectors.
- **`source_campaign_id` is whatever string the ESP uses.** Do not transform, strip, or pad — preserve the ESP's canonical identifier so debugging against the source system is straightforward.
- **Opens vs clicks.** Every event is exactly one of these two types. Bounces, unsubscribes, and complaints are out of scope for v1 (they belong in a future `lifecycle_events` table if needed).
- **Proxy / bot identification is NOT done in the connector.** The connector reports what the ESP's activity API reports. Any reclassification (human / SEG / AI-agent) happens downstream and is out of scope for v1.

## Connector's responsibilities vs the framework's responsibilities

| Responsibility | Who |
| --- | --- |
| Authenticate to the ESP | Connector |
| Paginate through API responses | Connector |
| Normalize timestamps to ISO8601 UTC | Connector |
| Map ESP activity types to `'open'`/`'click'` | Connector |
| Populate `BatchPayload` and return it | Connector |
| Hash recipient emails | Framework (`BaseConnector.ingest`) |
| Generate per-batch salt | Framework |
| Insert into SQLite | Framework |
| Compute batch/campaign metrics | Framework (`app/metrics.py`) |
| Render dashboard | Framework |
