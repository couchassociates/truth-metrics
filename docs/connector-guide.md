# How to add a new connector

A new connector is a new subdirectory under `connectors/`. The framework handles everything except the ESP-specific "how do I get the data and reshape it."

## Step 1 — Create the connector directory

```
connectors/
└── mynewsp/
    ├── __init__.py                    # empty
    ├── connector.py                   # subclass of BaseConnector
    ├── README.md                      # developer notes, API quick-reference
    └── mock/                          # sample API responses
        └── <anything>.json
```

## Step 2 — Subclass BaseConnector

```python
# connectors/mynewsp/connector.py
from .._base.base import (
    BaseConnector,
    BatchPayload,
    CampaignRecord,
    CredentialField,
    EventRecord,
    SendRecord,
)


class MyNewSpConnector(BaseConnector):
    SOURCE_SYSTEM = "mynewsp"
    LABEL = "My New ESP"

    CREDENTIAL_FIELDS = [
        CredentialField(name="api_key", label="API key", input_type="password"),
        CredentialField(name="lookback_days", label="Lookback window (days)",
                        required=False, placeholder="30"),
    ]

    def fetch_batch(self) -> BatchPayload:
        if self.use_mock:
            return self._fetch_mock()
        return self._fetch_live()

    def _fetch_mock(self) -> BatchPayload:
        # Read JSON from connectors/mynewsp/mock/ and build a BatchPayload.
        ...

    def _fetch_live(self) -> BatchPayload:
        # Authenticate to the ESP using self.credentials.
        # Page through activity. Return a BatchPayload.
        ...
```

## Step 3 — Register the connector

Add your connector class to the registry in `connectors/__init__.py`:

```python
from .mynewsp.connector import MyNewSpConnector

_REGISTRY: dict[str, Type[BaseConnector]] = {
    ...,
    "mynewsp": MyNewSpConnector,
}
```

## Step 4 — Ship mock data

Create one or more JSON files under `connectors/mynewsp/mock/` whose shape matches the ESP's API responses. Keep them small (a few campaigns, tens of events). Do not include real user data.

Mock data serves three purposes:

1. Dashboard demos without live ESP access.
2. Unit tests against realistic response shapes.
3. Quick sanity-checks during development without burning real API rate limit.

## Step 5 — Document

Write a `README.md` in the connector directory covering:

- Link to the ESP's API docs.
- Which API endpoints the connector uses and why.
- Authentication approach (OAuth2 / Basic / API key / etc.).
- Credential fields collected by the dashboard.
- Mock-data coverage.
- Status of live-mode implementation.

Also add a `docs/connectors/mynewsp.md` covering the user-facing setup flow — how a non-developer obtains credentials on the ESP's side and configures the connection in the dashboard.

## Step 6 — Tests

Add a `tests/test_mynewsp.py` covering at minimum:

- `_fetch_mock()` returns a well-formed `BatchPayload`.
- Field mapping is correct (an open in the fixture becomes an `'open'` event in the payload).
- Timestamps are parsed as ISO8601 UTC.

## Design notes

- Connectors should be stateless between calls. All state lives in SQLite.
- Connectors should never write to the database directly. They return a `BatchPayload`; the framework's `BaseConnector.ingest()` does the insertion.
- Connectors should not hash emails. The framework handles hashing so salt/algorithm is uniform.
- Prefer the connector's `mock/` directory over embedding test data in Python code — JSON fixtures are easier to edit and review.
