# Connecting to Oracle Eloqua

This page describes the user-facing setup for the Eloqua connector. For implementation-level detail (endpoints, request shapes, mock data structure), see `connectors/eloqua/README.md`.

## Prerequisites

- An Eloqua user account with API access.
- The **Site Name** (Eloqua calls this "Company") associated with your account. This is the value you enter in the top of the Eloqua login screen, above the username.
- Your Eloqua **username** and **password**.

If you do not have API access configured on your Eloqua account, your Eloqua administrator can grant it through the user's profile — no separate OAuth registration is required for Basic auth.

## Adding the connection in the dashboard

1. Open the dashboard (`http://127.0.0.1:5858`).
2. Go to **Connections → Oracle Eloqua → Add**.
3. Fill in:
   - **Display name** — any label (e.g. "Acme Eloqua — production").
   - **Site name** — your company name as it appears at the top of the Eloqua login screen.
   - **Username** — your Eloqua username.
   - **Password**.
   - **Lookback window (days)** — how far back to pull activity. Defaults to 30 if left blank.
4. Leave **Use mock data** unchecked for a live pull; check it if you want to preview the dashboard against sample fixtures without calling Eloqua.
5. Save.

## Running a pull

On the **Connections** page, click **Pull data** next to the connection. The dashboard redirects to the resulting batch detail page when the pull completes. The pull runs synchronously in the current request, so for large lookback windows it may take several seconds to a few minutes.

## Status

✅ Live mode is implemented. The connector pulls `EmailSend`, `EmailOpen`, and `EmailClickthrough` activities via Eloqua's Bulk API across the configured lookback window.

For pulls covering long lookbacks or large lists, the operation can take several minutes — the dashboard request blocks until the three sync jobs complete. Watch the terminal where `start.bat` is running for progress logs.

## Troubleshooting

- **"Eloqua rejected the credentials (401)"** — wrong site name, username, or password. Eloqua site names are case-sensitive — check exactly how it appears at the top of the Eloqua login screen.
- **"Eloqua login returned an empty response"** — credentials look fine to the API gateway but Eloqua silently returned no usable response, which usually means the site name and username were wrong even though no 401 came back. Re-check both.
- **"Eloqua sync did not complete within 600 seconds"** — the lookback window may be too large for a single Bulk API run. Reduce **Lookback (days)** on the connection and try again. If you regularly need longer windows, raise `SYNC_POLL_TIMEOUT_SECONDS` in `connectors/eloqua/connector.py`.
- **"Eloqua sync for X returned status='error'"** — Eloqua flagged the export itself as failed. Check the Eloqua admin UI under **Insight → Bulk API jobs** for the upstream error. Common causes: account not authorized for Bulk API, export filter referenced a field the account doesn't have permission to read.
- **No campaigns or events show up after a successful pull** — your Eloqua account may not have any activity in the lookback window, or the activities may not be associated with a campaign asset (Eloqua programs without a wrapping campaign produce activities with empty `Campaign.Id`). The connector still ingests sends/events but with the `AssetId` as the campaign id; if neither is populated, that row is dropped.
- **Pull blocks for a long time** — check the terminal for log lines like `Eloqua: polling EmailOpen sync /syncs/...`. A slow pull usually means a large lookback. Reduce the window and retry.

## Data the connector pulls

The connector fetches three Eloqua activity types and maps them to the canonical schema:

| Eloqua activity | Canonical event |
| --- | --- |
| `EmailSend` | `sends` row with `delivered_at` |
| `EmailOpen` | `events` row with `event_type = 'open'` |
| `EmailClickthrough` | `events` row with `event_type = 'click'` and `link_url` populated |

Bounces, unsubscribes, and other activity types are ignored in v1.
