# Mailchimp connector

Mock-only in v1. Scaffolded to demonstrate the canonical schema and populate the dashboard for demos.

## API reference

- Docs: <https://mailchimp.com/developer/marketing/api/>
- Auth: API key Basic auth. Keys have the form `<key>-<dc>` (e.g. `abc123-us19`); the data-center suffix determines the request base URL (e.g. `https://us19.api.mailchimp.com/3.0/...`).
- Endpoints used:
  - `GET /campaigns` — list of campaigns
  - `GET /reports/{campaign_id}/email-activity` — per-recipient open/click events
  - `GET /reports/{campaign_id}/sent-to` — per-recipient delivery status

## Credentials

- **API key** — full key including the data-center suffix.
- **Lookback window (days)** (optional, default 30).

## Mock data

- `mock/campaigns.json` — shape matches Mailchimp's `/campaigns` response.
- `mock/email-activity.json` — shape matches `/reports/{id}/email-activity` (one row per recipient, each containing a nested `activity` list of open/click events).

## Status

- ✅ Credential schema
- ✅ Mock mode
- 🚧 Live mode — planned sequence below.

## Planned live-mode sequence

1. Parse data-center from API key suffix to derive the base URL.
2. `GET /3.0/campaigns?since_send_time={N days ago}` — campaign metadata.
3. For each campaign: `GET /3.0/reports/{campaign_id}/email-activity?count=1000&offset=...` — paginated activity.
4. Optionally cross-reference `GET /3.0/reports/{campaign_id}/sent-to` for bounced-vs-delivered distinction.
5. Transform into canonical `CampaignRecord` / `SendRecord` / `EventRecord` shapes.

## Bot-filter note

Mailchimp began shipping their native bot filter for email-click events on 2025-08-10 (see the [Mailchimp help doc on bot activity](https://mailchimp.com/help/about-bot-activity/)). When the live-mode flow is implemented, respect whatever filtering the user has configured on their Mailchimp account — do not attempt to reverse it. The canonical schema records events as the ESP reports them; any cross-source reconciliation happens downstream.
