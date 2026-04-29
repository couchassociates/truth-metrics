# Email Engagement Analyzer — documentation

| Topic | File |
| --- | --- |
| System architecture | [architecture.md](architecture.md) |
| Data model and tables | [data-model.md](data-model.md) |
| Canonical connector data format | [standardized-format.md](standardized-format.md) |
| How to add a new connector | [connector-guide.md](connector-guide.md) |
| Metric definitions (open rate / CTR / CTOR) | [metrics.md](metrics.md) |
| Dashboard behaviour | [dashboard.md](dashboard.md) |

## Per-connector documentation

| Connector | File | Live API |
| --- | --- | --- |
| Oracle Eloqua | [connectors/eloqua.md](connectors/eloqua.md) | In development |
| Adobe Marketo | [connectors/marketo.md](connectors/marketo.md) | Deferred — mock-only |
| Mailchimp | [connectors/mailchimp.md](connectors/mailchimp.md) | Deferred — mock-only |

Connectors also have short per-directory READMEs under `connectors/<name>/README.md`; those cover implementation-level detail (API endpoints, auth, mock data file structure). The `docs/connectors/*` files cover the user-visible setup path (obtaining credentials, configuring the connection, interpreting results).
