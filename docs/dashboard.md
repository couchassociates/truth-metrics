# Dashboard

## Pages

### Dashboard (`/`)

Table of all batches, ordered newest first:

- Ingested-at timestamp (UTC)
- Source system
- Connection name
- Period covered (earliest → latest event in the batch)
- Sends, opens, clicks, open rate, CTR, CTOR

Clicking a row drills into the batch detail.

### Batch detail (`/batches/<id>`)

- Batch metadata: ingested-at, period covered, record count, notes.
- Totals table: sends, opens, clicks and the three rates.
- Per-campaign breakdown: one row per campaign in the batch with the same columns.

### Connections (`/connections`)

- Table of configured ESP connections: source system, display name, mode (live API or mock), created/last-used timestamps.
- Actions per connection: **Pull data**, **Delete**.
- Below the table: a list of available connector types, each linking to a new-connection form.

### New connection (`/connections/new/<source_system>`)

- Form populated from the connector's `CREDENTIAL_FIELDS` declaration.
- Display-name field (free text).
- Optional `use_mock` checkbox — if checked, the connection reads from connector-local mock files instead of calling the ESP's API.
- Saves to `connections` table on submit.

## Page behaviour

- No JavaScript framework. One `style.css` file, all interaction via standard HTML forms.
- No client-side validation beyond HTML `required` attribute. Server-side validation returns 400 with a human-readable error.
- No auth. The server binds to `127.0.0.1:5858` and is intended for single-operator local use.

## What the dashboard does not do (yet)

- No filter by source system, date range, or campaign on the batch list.
- No export (CSV, JSON) from the UI; everything is queryable against `data/working.db` with any SQLite client.
- No comparison across batches (deferred; out of v1 scope).
- No charts. Plain tables only. Grass-roots intent: inspectable first, pretty later.
