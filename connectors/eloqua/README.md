# Eloqua connector

Connects to Oracle Eloqua's REST + Bulk API to pull email activity (sends, opens, clickthroughs).

## API reference

- Overview: <https://docs.oracle.com/en/cloud/saas/marketing/eloqua-rest-api/>
- Authentication (Basic): <https://docs.oracle.com/en/cloud/saas/marketing/eloqua-develop/Developers/GettingStarted/Authentication/authentication.htm>
- Base-URL discovery: <https://login.eloqua.com/id>
- Activity types reference: `EmailSend`, `EmailOpen`, `EmailClickthrough` (+ bounce types we don't ingest in v1)

## Credentials

Eloqua Basic auth uses a `site_name\username:password` triple. The Marketing Cloud API will reject requests from the wrong pod, so we first hit `https://login.eloqua.com/id` to discover the correct base URL for the authenticated user, then hit the REST / Bulk endpoints under that base.

Fields the dashboard collects:

- **Site name** — the Eloqua "Company" (e.g. `AcmeCorp`).
- **Username**.
- **Password**.
- **Lookback window (days)** — how far back to pull activity. Default 30.

All four are stored in `data/working.db` under the `connections` table in the `credentials_json` column.

## Mock data

`mock/campaigns.json` and `mock/activities.json` ship with a small set of hand-crafted fixtures that match the Eloqua REST + Bulk response shapes. They let the dashboard be exercised without live access.

Fixture coverage:
- 3 campaigns
- ~20 sends across the three campaigns
- A mix of opens and clicks, with realistic timestamp offsets from each send
- A few user-agent / IP combinations representative of both humans and scanners

When `use_mock` is set on a connection, `fetch_batch()` reads these files and skips the API call.

## Implementation status

- ✅ Credential schema
- ✅ Mock mode
- ✅ Live-mode authentication (base-URL discovery)
- ✅ Live-mode activity pull (Bulk API; see implementation in `connector.py`)
- ✅ Mocked-HTTP test coverage (`tests/test_eloqua_live.py`)

## Live-mode sequence (implemented)

For each of the three activity types (`EmailSend`, `EmailOpen`, `EmailClickthrough`):

1. **Login.** `GET https://login.eloqua.com/id` with Basic auth (`<site_name>\<username>:<password>`) returns the per-account base URL. Done once per pull.
2. **Create export.** `POST {base}/API/Bulk/2.0/activities/exports` with a definition body:
   ```json
   {
     "name": "Email Engagement Analyzer — EmailOpen",
     "fields": {
       "ActivityId": "{{Activity.Id}}",
       "ActivityType": "{{Activity.Type}}",
       "ActivityDate": "{{Activity.CreatedAt}}",
       "EmailAddress": "{{Activity.Field(EmailAddress)}}",
       "AssetId": "{{Activity.Asset.Id}}",
       "AssetName": "{{Activity.Asset.Name}}",
       "CampaignId": "{{Activity.Campaign.Id}}",
       "ContactId": "{{Activity.Contact.Id}}",
       "IpAddress": "{{Activity.Field(IpAddress)}}"
     },
     "filter": "'{{Activity.Type}}'='EmailOpen' AND '{{Activity.CreatedAt}}'>='2026-03-27 00:00:00.000'"
   }
   ```
   Click exports also include `EmailWebLink`. Returns `{ "uri": "/activities/exports/<id>" }`.
3. **Trigger sync.** `POST {base}/API/Bulk/2.0/syncs` with `{"syncedInstanceUri": "<uri>"}`. Returns `{ "uri": "/syncs/<id>" }`.
4. **Poll.** `GET {base}{sync_uri}` every 2 seconds. Wait for `status == "success"`. Treat `warning` as recoverable; `error` raises `ConnectorRuntimeError`. Default timeout: 10 minutes.
5. **Read paged data.** `GET {base}{sync_uri}/data?limit=1000&offset=N`. Increment `offset` until `hasMore == false`.
6. **Cleanup (best-effort).** `DELETE {base}{export_uri}`. Failures are logged and ignored — Eloqua expires unused exports automatically.

After all three exports complete, the connector merges the rows, derives the campaign list from unique `AssetId` values across activities, normalizes timestamps from `yyyy-MM-dd HH:mm:ss.SSS` → ISO-8601 with `Z`, and returns a `BatchPayload`.

## Tunables

Defined at the top of `connector.py`:

- `SYNC_POLL_INTERVAL_SECONDS = 2.0`
- `SYNC_POLL_TIMEOUT_SECONDS = 600` (10 minutes)
- `DATA_PAGE_LIMIT = 1000`
- `HTTP_TIMEOUT_SECONDS = 60.0`

## Logging

The connector logs to the `connectors.eloqua` logger at `INFO` for major milestones (export submitted, sync polled, page read) and `DEBUG` for per-poll detail. Default Flask config prints `INFO` to stderr — visible in the terminal where `start.bat` is running.
