# Marketo (Adobe) connector

Mock-only in v1. Scaffolded to prove the canonical schema generalizes and to populate the dashboard with a second data source for demos.

## API reference

- Docs: <https://developer.adobe.com/marketo-apis/api/>
- Activity types: `6` = Send Email, `10` = Open Email, `11` = Click Email.
- Authentication: OAuth2 client-credentials grant using Munchkin ID + Client ID + Client Secret.

## Credentials

Collected by the dashboard:

- **Munchkin ID** (account identifier, e.g. `123-ABC-456`)
- **Client ID**
- **Client Secret**
- **Lookback window (days)** (optional, default 30)

## Mock data

`mock/activities.json` contains a small set of sample activities shaped to match Marketo's documented REST response fields (`campaignId`, `leadEmail`, `activityTypeId`, `activityDate`, etc.).

## Status

- ✅ Credential schema
- ✅ Mock mode
- 🚧 Live mode — planned sequence below.

## Planned live-mode sequence

1. `GET https://{munchkin_id}.mktorest.com/identity/oauth/token?grant_type=client_credentials&client_id=...&client_secret=...` — obtain bearer token.
2. `GET https://{munchkin_id}.mktorest.com/rest/v1/activities/pagingtoken.json?sinceDatetime={N days ago}` — obtain paging token.
3. `GET https://{munchkin_id}.mktorest.com/rest/v1/activities.json?activityTypeIds=6,10,11&nextPageToken={token}` — page through activities.
4. Join to `GET /rest/v1/campaigns.json?id={...}` for campaign metadata.
5. Transform rows into the canonical `CampaignRecord` / `SendRecord` / `EventRecord` shapes.
