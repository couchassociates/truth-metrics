"""Eloqua live-mode tests with mocked HTTP.

We can't hit a real Eloqua instance from CI, so we stub ``requests.Session``
methods with ``unittest.mock`` and verify:

- The full Bulk API workflow runs (login → 3 exports → 3 syncs → poll → paged data).
- Eloqua-shaped responses are mapped to the canonical schema correctly.
- Auth errors, missing fields, and sync failures raise the right connector errors.
- Timestamp normalization handles Eloqua's space-separated format.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from connectors._base.base import ConnectorConfigError, ConnectorRuntimeError
from connectors.eloqua.connector import EloquaConnector, _bulk_path, _normalize_timestamp


# ----------------------------------------------------------------------
# URL qualification — regression for the empty-body bug from 2026-04-27
# ----------------------------------------------------------------------

def test_bulk_path_prepends_api_prefix():
    """Bulk API ``uri`` fields are relative to /API/Bulk/2.0; we must qualify them."""
    assert _bulk_path("/syncs/23118") == "/API/Bulk/2.0/syncs/23118"
    assert _bulk_path("/activities/exports/10543") == "/API/Bulk/2.0/activities/exports/10543"


def test_bulk_path_idempotent():
    assert _bulk_path("/API/Bulk/2.0/syncs/23118") == "/API/Bulk/2.0/syncs/23118"


def test_bulk_path_handles_missing_leading_slash():
    assert _bulk_path("syncs/23118") == "/API/Bulk/2.0/syncs/23118"


# ----------------------------------------------------------------------
# Validated credentials
# ----------------------------------------------------------------------

def test_validated_credentials_missing_password_raises():
    c = EloquaConnector(credentials={"site_name": "Acme", "username": "u"}, use_mock=False)
    with pytest.raises(ConnectorConfigError, match="password"):
        c._validated_credentials()


def test_validated_credentials_lookback_must_be_int():
    c = EloquaConnector(
        credentials={"site_name": "Acme", "username": "u", "password": "p", "lookback_days": "not-a-number"},
        use_mock=False,
    )
    with pytest.raises(ConnectorConfigError, match="whole number"):
        c._validated_credentials()


def test_validated_credentials_lookback_default_30():
    c = EloquaConnector(
        credentials={"site_name": "Acme", "username": "u", "password": "p"},
        use_mock=False,
    )
    site, user, pwd, lookback = c._validated_credentials()
    assert (site, user, pwd, lookback) == ("Acme", "u", "p", 30)


def test_validated_credentials_lookback_blank_string_uses_default():
    c = EloquaConnector(
        credentials={"site_name": "Acme", "username": "u", "password": "p", "lookback_days": "   "},
        use_mock=False,
    )
    _, _, _, lookback = c._validated_credentials()
    assert lookback == 30


# ----------------------------------------------------------------------
# Timestamp normalization
# ----------------------------------------------------------------------

def test_export_definition_send_excludes_ip_and_weblink():
    """Regression: Eloqua rejects EmailSend exports that include IpAddress."""
    d = EloquaConnector._activity_export_definition("EmailSend", "2026-03-27 00:00:00.000")
    assert "IpAddress" not in d["fields"]
    assert "EmailWebLink" not in d["fields"]
    # Universal fields still present.
    assert d["fields"]["EmailAddress"] == "{{Activity.Field(EmailAddress)}}"
    assert d["fields"]["AssetId"] == "{{Activity.Asset.Id}}"
    assert d["fields"]["ActivityDate"] == "{{Activity.CreatedAt}}"


def test_export_definition_open_includes_ip_excludes_weblink():
    d = EloquaConnector._activity_export_definition("EmailOpen", "2026-03-27 00:00:00.000")
    assert d["fields"]["IpAddress"] == "{{Activity.Field(IpAddress)}}"
    assert "EmailWebLink" not in d["fields"]


def test_export_definition_click_includes_ip_and_weblink():
    d = EloquaConnector._activity_export_definition("EmailClickthrough", "2026-03-27 00:00:00.000")
    assert d["fields"]["IpAddress"] == "{{Activity.Field(IpAddress)}}"
    assert d["fields"]["EmailWebLink"] == "{{Activity.Field(EmailWebLink)}}"


def test_export_definition_filter_pins_activity_type_and_date():
    d = EloquaConnector._activity_export_definition("EmailSend", "2026-03-27 00:00:00.000")
    assert "'{{Activity.Type}}'='EmailSend'" in d["filter"]
    assert "'{{Activity.CreatedAt}}'>='2026-03-27 00:00:00.000'" in d["filter"]


def test_normalize_timestamp_eloqua_native_form():
    assert _normalize_timestamp("2026-04-22 18:34:01.123") == "2026-04-22T18:34:01.123Z"


def test_normalize_timestamp_already_iso_z():
    assert _normalize_timestamp("2026-04-22T18:34:01Z") == "2026-04-22T18:34:01Z"


def test_normalize_timestamp_already_iso_no_z():
    assert _normalize_timestamp("2026-04-22T18:34:01") == "2026-04-22T18:34:01Z"


def test_normalize_timestamp_empty():
    assert _normalize_timestamp(None) is None
    assert _normalize_timestamp("") is None
    assert _normalize_timestamp("   ") is None


# ----------------------------------------------------------------------
# Base URL discovery
# ----------------------------------------------------------------------

def test_discover_base_url_401_raises_config_error():
    fake_resp = MagicMock(status_code=401, text="not authorized")
    with patch("connectors.eloqua.connector.requests.get", return_value=fake_resp):
        with pytest.raises(ConnectorConfigError, match="rejected"):
            EloquaConnector._discover_base_url("Acme", "u", "p")


def test_discover_base_url_returns_base_when_present():
    fake_resp = MagicMock(
        status_code=200,
        text='{"urls":{"base":"https://secure.p01.eloqua.com"}}',
    )
    fake_resp.json.return_value = {"urls": {"base": "https://secure.p01.eloqua.com"}}
    with patch("connectors.eloqua.connector.requests.get", return_value=fake_resp):
        base = EloquaConnector._discover_base_url("Acme", "u", "p")
    assert base == "https://secure.p01.eloqua.com"


def test_discover_base_url_missing_base_raises_runtime():
    fake_resp = MagicMock(status_code=200, text='{"urls":{}}')
    fake_resp.json.return_value = {"urls": {}}
    with patch("connectors.eloqua.connector.requests.get", return_value=fake_resp):
        with pytest.raises(ConnectorRuntimeError, match="base URL"):
            EloquaConnector._discover_base_url("Acme", "u", "p")


def test_discover_base_url_network_error_raises_runtime():
    with patch("connectors.eloqua.connector.requests.get", side_effect=requests.ConnectionError("nope")):
        with pytest.raises(ConnectorRuntimeError, match="login.eloqua.com"):
            EloquaConnector._discover_base_url("Acme", "u", "p")


# ----------------------------------------------------------------------
# Full live-mode workflow with everything mocked
# ----------------------------------------------------------------------

def _make_session_responder(responses_by_url: dict[tuple[str, str], list[dict]]):
    """Return a MagicMock session whose ``get/post/delete`` look up the next
    canned response by ``(method, url-prefix)`` pair."""
    counters = {key: 0 for key in responses_by_url}

    def _respond(method: str, url: str, **_kwargs):
        for (m, prefix), responses in responses_by_url.items():
            if m == method and url.startswith(prefix):
                idx = counters[(m, prefix)]
                counters[(m, prefix)] = min(idx + 1, len(responses) - 1)
                spec = responses[idx]
                resp = MagicMock()
                resp.status_code = spec["status_code"]
                resp.text = spec.get("text", "")
                resp.json.return_value = spec.get("json", {})
                return resp
        raise AssertionError(f"unexpected {method} {url}")

    session = MagicMock()
    session.get.side_effect = lambda url, **kw: _respond("GET", url, **kw)
    session.post.side_effect = lambda url, **kw: _respond("POST", url, **kw)
    session.delete.side_effect = lambda url, **kw: _respond("DELETE", url, **kw)
    return session


def _eloqua_responses():
    """Build canned responses for a complete pull with realistic-looking rows."""
    base = "https://secure.p01.eloqua.com"

    # 1 export create per type → 3 entries; same URI structure each time.
    create_export = {
        "status_code": 201,
        "json": {"uri": "/activities/exports/123"},
    }
    sync_create = {
        "status_code": 201,
        "json": {"uri": "/syncs/456"},
    }
    sync_pending = {"status_code": 200, "json": {"status": "pending"}}
    sync_success = {"status_code": 200, "json": {"status": "success"}}

    send_data_page = {
        "status_code": 200,
        "json": {
            "items": [
                {
                    "ActivityId": "1",
                    "ActivityType": "EmailSend",
                    "ActivityDate": "2026-04-22 14:00:00.000",
                    "EmailAddress": "alice@example.com",
                    "AssetId": "9001",
                    "AssetName": "Spring Promo",
                    "CampaignId": "501",
                },
                {
                    "ActivityId": "2",
                    "ActivityType": "EmailSend",
                    "ActivityDate": "2026-04-22 14:00:01.000",
                    "EmailAddress": "bob@example.com",
                    "AssetId": "9001",
                    "AssetName": "Spring Promo",
                    "CampaignId": "501",
                },
            ],
            "hasMore": False,
        },
    }

    open_data_page = {
        "status_code": 200,
        "json": {
            "items": [
                {
                    "ActivityId": "10",
                    "ActivityType": "EmailOpen",
                    "ActivityDate": "2026-04-22 14:00:02.000",
                    "EmailAddress": "alice@example.com",
                    "AssetId": "9001",
                    "AssetName": "Spring Promo",
                    "IpAddress": "20.15.240.10",
                },
                {
                    "ActivityId": "11",
                    "ActivityType": "EmailOpen",
                    "ActivityDate": "2026-04-22 16:22:41.000",
                    "EmailAddress": "alice@example.com",
                    "AssetId": "9001",
                    "AssetName": "Spring Promo",
                    "IpAddress": "98.123.45.67",
                },
            ],
            "hasMore": False,
        },
    }

    click_data_page = {
        "status_code": 200,
        "json": {
            "items": [
                {
                    "ActivityId": "20",
                    "ActivityType": "EmailClickthrough",
                    "ActivityDate": "2026-04-22 16:23:12.000",
                    "EmailAddress": "alice@example.com",
                    "AssetId": "9001",
                    "AssetName": "Spring Promo",
                    "IpAddress": "98.123.45.67",
                    "EmailWebLink": "https://example.com/spring",
                },
            ],
            "hasMore": False,
        },
    }

    delete_resp = {"status_code": 204, "json": {}}

    return {
        ("POST", f"{base}/API/Bulk/2.0/activities/exports"):
            [create_export, create_export, create_export],
        ("POST", f"{base}/API/Bulk/2.0/syncs"):
            [sync_create, sync_create, sync_create],
        # GET on /API/Bulk/2.0/syncs/<id>: data endpoint matched first because
        # its prefix is more specific.
        ("GET", f"{base}/API/Bulk/2.0/syncs/456/data"):
            [send_data_page, open_data_page, click_data_page],
        ("GET", f"{base}/API/Bulk/2.0/syncs/456"):
            [sync_pending, sync_success, sync_pending, sync_success, sync_pending, sync_success],
        ("DELETE", f"{base}/API/Bulk/2.0/activities/exports/123"):
            [delete_resp, delete_resp, delete_resp],
    }, base


def test_live_full_workflow(monkeypatch):
    responses, base = _eloqua_responses()

    # Stub _discover_base_url to skip the login round-trip.
    monkeypatch.setattr(
        EloquaConnector, "_discover_base_url",
        staticmethod(lambda site, user, pwd: base),
    )
    # Stub time.sleep so polling is instant.
    monkeypatch.setattr("connectors.eloqua.connector.time.sleep", lambda _: None)
    # Replace the requests.Session() returned in _fetch_live with our canned responder.
    fake_session = _make_session_responder(responses)
    fake_session.auth = ("",)
    monkeypatch.setattr(
        "connectors.eloqua.connector.requests.Session",
        lambda: fake_session,
    )

    connector = EloquaConnector(
        credentials={
            "site_name": "Acme",
            "username": "u",
            "password": "p",
            "lookback_days": "7",
        },
        use_mock=False,
    )
    payload = connector.fetch_batch()

    # 2 sends, 2 opens, 1 click → 1 campaign
    assert len(payload.sends) == 2
    assert len({(e.event_type, e.event_timestamp) for e in payload.events}) == 3
    assert {e.event_type for e in payload.events} == {"open", "click"}
    assert len(payload.campaigns) == 1
    assert payload.campaigns[0].source_campaign_id == "9001"
    assert payload.campaigns[0].name == "Spring Promo"

    # Click event has link_url, opens don't.
    clicks = [e for e in payload.events if e.event_type == "click"]
    opens = [e for e in payload.events if e.event_type == "open"]
    assert clicks[0].link_url == "https://example.com/spring"
    assert all(o.link_url is None for o in opens)

    # Timestamps are ISO-8601 with trailing Z.
    for event in payload.events:
        assert event.event_timestamp.endswith("Z")
        assert "T" in event.event_timestamp

    # Period covers the full event range.
    assert payload.period_start.startswith("2026-04-22T14:00:00")
    assert payload.period_end.startswith("2026-04-22T16:23:12")


def test_live_sync_error_raises_runtime(monkeypatch):
    """If a sync ever returns status='error', the connector raises ConnectorRuntimeError."""
    base = "https://secure.p01.eloqua.com"
    responses = {
        ("POST", f"{base}/API/Bulk/2.0/activities/exports"):
            [{"status_code": 201, "json": {"uri": "/activities/exports/X"}}],
        ("POST", f"{base}/API/Bulk/2.0/syncs"):
            [{"status_code": 201, "json": {"uri": "/syncs/Y"}}],
        ("GET", f"{base}/API/Bulk/2.0/syncs/Y"):
            [{"status_code": 200, "json": {"status": "error"}}],
    }

    monkeypatch.setattr(
        EloquaConnector, "_discover_base_url",
        staticmethod(lambda site, user, pwd: base),
    )
    monkeypatch.setattr("connectors.eloqua.connector.time.sleep", lambda _: None)
    monkeypatch.setattr(
        "connectors.eloqua.connector.requests.Session",
        lambda: _make_session_responder(responses),
    )

    connector = EloquaConnector(
        credentials={"site_name": "Acme", "username": "u", "password": "p"},
        use_mock=False,
    )
    with pytest.raises(ConnectorRuntimeError, match="status='error'"):
        connector.fetch_batch()


def test_live_empty_body_on_poll_raises_clear_runtime_error(monkeypatch):
    """Regression: when Eloqua returns 200 with empty body (e.g. wrong path),
    we surface a clear ConnectorRuntimeError instead of bare JSONDecodeError."""
    base = "https://secure.p01.eloqua.com"

    class EmptyBodyResp:
        status_code = 200
        text = ""
        def json(self):
            import json as _json
            raise _json.JSONDecodeError("Expecting value", "", 0)

    responses = {
        ("POST", f"{base}/API/Bulk/2.0/activities/exports"):
            [{"status_code": 201, "json": {"uri": "/activities/exports/X"}}],
        ("POST", f"{base}/API/Bulk/2.0/syncs"):
            [{"status_code": 201, "json": {"uri": "/syncs/Y"}}],
    }
    counters = {key: 0 for key in responses}

    def _respond(method, url, **_kwargs):
        # Special-case: any GET to /API/Bulk/2.0/syncs/Y returns empty body.
        if method == "GET" and url.startswith(f"{base}/API/Bulk/2.0/syncs/Y"):
            return EmptyBodyResp()
        for (m, prefix), specs in responses.items():
            if m == method and url.startswith(prefix):
                idx = counters[(m, prefix)]
                counters[(m, prefix)] = min(idx + 1, len(specs) - 1)
                spec = specs[idx]
                resp = MagicMock()
                resp.status_code = spec["status_code"]
                resp.text = spec.get("text", "")
                resp.json.return_value = spec.get("json", {})
                return resp
        raise AssertionError(f"unexpected {method} {url}")

    fake_session = MagicMock()
    fake_session.get.side_effect = lambda url, **kw: _respond("GET", url, **kw)
    fake_session.post.side_effect = lambda url, **kw: _respond("POST", url, **kw)

    monkeypatch.setattr(
        EloquaConnector, "_discover_base_url",
        staticmethod(lambda site, user, pwd: base),
    )
    monkeypatch.setattr("connectors.eloqua.connector.time.sleep", lambda _: None)
    monkeypatch.setattr(
        "connectors.eloqua.connector.requests.Session",
        lambda: fake_session,
    )

    connector = EloquaConnector(
        credentials={"site_name": "Acme", "username": "u", "password": "p"},
        use_mock=False,
    )
    with pytest.raises(ConnectorRuntimeError, match="non-JSON response"):
        connector.fetch_batch()
