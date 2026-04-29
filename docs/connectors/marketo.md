# Connecting to Adobe Marketo

**Live mode not yet implemented.** The connector ships with mock data only in v1. The notes below describe the planned live-mode flow for when we have a Marketo sandbox to test against.

## Prerequisites (for future live mode)

- A Marketo instance with REST API access.
- A Marketo **service user** with permission to read activities (not your normal login).
- An **API-only Launchpoint service** registered in Marketo Admin:
  - Admin → Launchpoint → New → "New Service"
  - Assign the service user to it
  - Copy the **Client ID** and **Client Secret**
- Your **Munchkin ID** (Admin → Web Services → SOAP API → shows the Munchkin ID).

## Adding the connection in the dashboard

1. Open the dashboard.
2. Go to **Connections → Adobe Marketo → Add**.
3. Fill in:
   - **Display name**.
   - **Munchkin ID** (e.g. `123-ABC-456`).
   - **Client ID** from your Launchpoint service.
   - **Client Secret** from your Launchpoint service.
   - **Lookback window (days)** — defaults to 30.
4. **Check "Use mock data"** — live mode is not implemented yet.
5. Save.

## Status

- Mock mode: ✅
- Live mode: 🚧 Scaffolded, not yet implemented.

When live mode ships, the connector will:

1. Obtain a bearer token via OAuth2 client-credentials against `https://{munchkin_id}.mktorest.com/identity/oauth/token`.
2. Request an activities paging token for `sinceDatetime = now() - lookback_days`.
3. Page through `/rest/v1/activities.json?activityTypeIds=6,10,11` until exhausted.
4. Join to `/rest/v1/campaigns.json?id=...` for campaign metadata.
5. Map each activity to the canonical schema.

## Data the connector will pull

| Marketo `activityTypeId` | Meaning | Canonical event |
| --- | --- | --- |
| 6 | Send Email | `sends` row |
| 10 | Open Email | `events` row with `event_type = 'open'` |
| 11 | Click Email | `events` row with `event_type = 'click'` |
