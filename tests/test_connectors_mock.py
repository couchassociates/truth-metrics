"""Smoke tests for each connector's mock-mode fetch.

These verify that every connector:

- Can run ``fetch_batch(use_mock=True)`` without errors.
- Returns a ``BatchPayload`` with non-empty campaigns / sends / events.
- Has correctly-shaped timestamps (ISO8601-compatible strings).
- Maps event_type to exactly ``'open'`` or ``'click'``.
"""
from __future__ import annotations

import re

import pytest

from connectors import _REGISTRY
from connectors._base.base import BatchPayload


ISO8601_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:?\d{2})?$")


@pytest.mark.parametrize("source_system,connector_class", sorted(_REGISTRY.items()))
def test_mock_fetch_returns_batch(source_system, connector_class):
    connector = connector_class(credentials={}, use_mock=True)
    payload = connector.fetch_batch()

    assert isinstance(payload, BatchPayload)
    assert payload.campaigns, f"{source_system} mock produced no campaigns"
    assert payload.sends, f"{source_system} mock produced no sends"
    assert payload.events, f"{source_system} mock produced no events"


@pytest.mark.parametrize("source_system,connector_class", sorted(_REGISTRY.items()))
def test_mock_event_types_are_canonical(source_system, connector_class):
    connector = connector_class(credentials={}, use_mock=True)
    payload = connector.fetch_batch()
    for event in payload.events:
        assert event.event_type in {"open", "click"}, (
            f"{source_system}: unexpected event_type {event.event_type!r}"
        )


@pytest.mark.parametrize("source_system,connector_class", sorted(_REGISTRY.items()))
def test_mock_timestamps_look_iso8601(source_system, connector_class):
    connector = connector_class(credentials={}, use_mock=True)
    payload = connector.fetch_batch()

    for event in payload.events:
        assert ISO8601_RE.match(event.event_timestamp), (
            f"{source_system}: event_timestamp {event.event_timestamp!r} doesn't look ISO8601"
        )

    for send in payload.sends:
        if send.delivered_at is not None:
            assert ISO8601_RE.match(send.delivered_at), (
                f"{source_system}: delivered_at {send.delivered_at!r} doesn't look ISO8601"
            )

    for campaign in payload.campaigns:
        if campaign.send_timestamp is not None:
            assert ISO8601_RE.match(campaign.send_timestamp), (
                f"{source_system}: send_timestamp {campaign.send_timestamp!r} doesn't look ISO8601"
            )


@pytest.mark.parametrize("source_system,connector_class", sorted(_REGISTRY.items()))
def test_click_events_have_link_url(source_system, connector_class):
    connector = connector_class(credentials={}, use_mock=True)
    payload = connector.fetch_batch()

    clicks = [e for e in payload.events if e.event_type == "click"]
    assert clicks, f"{source_system} mock has no click events"
    for click in clicks:
        assert click.link_url, (
            f"{source_system}: click event missing link_url: {click!r}"
        )


@pytest.mark.parametrize("source_system,connector_class", sorted(_REGISTRY.items()))
def test_open_events_have_no_link_url(source_system, connector_class):
    connector = connector_class(credentials={}, use_mock=True)
    payload = connector.fetch_batch()

    for event in payload.events:
        if event.event_type == "open":
            assert event.link_url is None, (
                f"{source_system}: open event has link_url (should be None): {event!r}"
            )
