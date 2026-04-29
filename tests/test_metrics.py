"""Tests for app/metrics.py — the batch/campaign summary math."""
from __future__ import annotations

import math

from app.metrics import EngagementSummary, batch_summary, campaign_summary, format_rate


def test_engagement_summary_rates():
    s = EngagementSummary(sends=100, unique_opens=40, unique_clicks=5)
    assert s.open_rate == 0.40
    assert s.click_through_rate == 0.05
    assert math.isclose(s.click_to_open_rate, 0.125)


def test_engagement_summary_zero_sends():
    s = EngagementSummary(sends=0, unique_opens=0, unique_clicks=0)
    assert s.open_rate is None
    assert s.click_through_rate is None
    assert s.click_to_open_rate is None


def test_engagement_summary_zero_opens():
    s = EngagementSummary(sends=100, unique_opens=0, unique_clicks=0)
    assert s.open_rate == 0.0
    assert s.click_through_rate == 0.0
    assert s.click_to_open_rate is None


def test_batch_summary_counts_unique(seeded_batch):
    conn, batch_id = seeded_batch
    summary = batch_summary(conn, batch_id)
    assert summary.sends == 10
    assert summary.unique_opens == 6  # duplicate second open by same recipient collapsed
    assert summary.unique_clicks == 3


def test_batch_summary_rates(seeded_batch):
    conn, batch_id = seeded_batch
    summary = batch_summary(conn, batch_id)
    assert summary.open_rate == 0.6
    assert summary.click_through_rate == 0.3
    assert summary.click_to_open_rate == 0.5


def test_campaign_summary_matches_batch_when_one_campaign(seeded_batch):
    conn, batch_id = seeded_batch
    campaign = campaign_summary(conn, batch_id, "camp-1")
    batch = batch_summary(conn, batch_id)
    assert campaign.sends == batch.sends
    assert campaign.unique_opens == batch.unique_opens
    assert campaign.unique_clicks == batch.unique_clicks


def test_format_rate():
    assert format_rate(None) == "—"
    assert format_rate(0.12345) == "12.35%"
    assert format_rate(0.0) == "0.00%"
    assert format_rate(1.0) == "100.00%"
