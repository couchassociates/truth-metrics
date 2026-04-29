# Connecting to Mailchimp

**Live mode not yet implemented.** The connector ships with mock data only in v1. Notes below describe the planned live-mode flow.

## Prerequisites (for future live mode)

- A Mailchimp account on a paid tier (the free tier does not support the reports API).
- An **API key** from **Account → Extras → API keys**. Mailchimp API keys have the format `<key>-<data-center>`, e.g. `abc123def456-us19`. The data-center suffix determines the request base URL.

## Adding the connection in the dashboard

1. Go to **Connections → Mailchimp → Add**.
2. Fill in:
   - **Display name**.
   - **API key** — paste the full key including the data-center suffix.
   - **Lookback window (days)** — defaults to 30.
3. **Check "Use mock data"** until live mode ships.
4. Save.

## Status

- Mock mode: ✅
- Live mode: 🚧 Scaffolded, not yet implemented.

When live mode ships, the connector will:

1. Parse the data-center from the API key suffix.
2. Hit `GET /3.0/campaigns?since_send_time=<N days ago>` for campaign metadata.
3. For each campaign: page through `GET /3.0/reports/{campaign_id}/email-activity` for opens and clicks.
4. Optionally cross-reference `GET /3.0/reports/{campaign_id}/sent-to` to distinguish delivered vs bounced.
5. Map to canonical schema.

## A note on Mailchimp's own bot filter

Mailchimp began filtering bot activity for opens + SMS on 2025-07-10 and extended to email clicks on 2025-08-10. Users can toggle the filter per-metric under **Analytics → Analytics settings → Bot activity**. The Analyzer ingests whatever Mailchimp's API returns — so the reported numbers here reflect the filter's current state for that account. Flip the Mailchimp filter off if you want Analyzer to see unfiltered data.
