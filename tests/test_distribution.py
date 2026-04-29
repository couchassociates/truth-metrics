"""Tests for app/distribution.py — the methodology layer."""
from __future__ import annotations

import sqlite3

import pytest

from app.distribution import (
    EventDelta,
    HISTOGRAM_BIN_EDGES,
    TAU_VALUES_SECONDS,
    closest_tau_index,
    compute_histogram,
    find_inflection_point,
    format_duration,
    get_event_deltas,
    per_recipient_max_delta,
    truth_curve,
)


# ----------------------------------------------------------------------
# Helpers for constructing synthetic deltas
# ----------------------------------------------------------------------

def _make_deltas(spec):
    """spec = list of (recipient, event_type, delta_seconds)."""
    return [EventDelta(r, t, float(d)) for r, t, d in spec]


# ----------------------------------------------------------------------
# per_recipient_max_delta
# ----------------------------------------------------------------------

def test_per_recipient_max_delta_takes_latest():
    deltas = _make_deltas([
        ("alice", "open", 5),
        ("alice", "open", 600),  # later open
        ("alice", "open", 60),
        ("bob", "open", 3),
    ])
    out = sorted(per_recipient_max_delta(deltas, "open"))
    assert out == [3.0, 600.0]


def test_per_recipient_max_delta_filters_by_event_type():
    deltas = _make_deltas([
        ("alice", "open", 100),
        ("alice", "click", 50),
        ("bob", "click", 200),
    ])
    assert per_recipient_max_delta(deltas, "click") == [50.0, 200.0]


# ----------------------------------------------------------------------
# truth_curve
# ----------------------------------------------------------------------

def test_truth_curve_starts_at_reported_rate():
    deltas = _make_deltas([
        ("alice", "open", 10),
        ("bob",   "open", 1000),
    ])
    rows = truth_curve(deltas, total_sends=10, event_type="open")
    assert rows[0]["tau"] == 0
    assert rows[0]["count"] == 2  # both openers count at τ=0
    assert rows[0]["rate"] == 0.2


def test_truth_curve_monotonically_decreases():
    deltas = _make_deltas([
        ("a", "open", 1),
        ("b", "open", 5),
        ("c", "open", 30),
        ("d", "open", 600),
        ("e", "open", 86400),
    ])
    rows = truth_curve(deltas, total_sends=10, event_type="open")
    rates = [r["rate"] for r in rows]
    assert all(rates[i] >= rates[i + 1] for i in range(len(rates) - 1))


def test_truth_curve_filters_correctly_at_specific_tau():
    deltas = _make_deltas([
        ("a", "open", 5),     # filtered out at τ=10
        ("b", "open", 30),    # survives τ=10, filtered at τ=60
        ("c", "open", 600),   # survives τ=60, τ=300
    ])
    rows = truth_curve(deltas, total_sends=3, event_type="open")
    by_tau = {r["tau"]: r for r in rows}
    assert by_tau[0]["count"] == 3
    assert by_tau[10]["count"] == 2   # only a is gone
    assert by_tau[60]["count"] == 1   # a + b gone
    assert by_tau[600]["count"] == 0  # all gone (max-Δt = 600 doesn't survive τ=600 strictly)


def test_truth_curve_zero_sends_returns_zero_rate():
    rows = truth_curve([], total_sends=0, event_type="open")
    assert all(r["rate"] == 0.0 for r in rows)


# ----------------------------------------------------------------------
# Histogram
# ----------------------------------------------------------------------

def test_histogram_bins_each_event_exactly_once():
    deltas = _make_deltas([
        ("a", "open", 0.6),
        ("b", "open", 1.5),
        ("c", "open", 8),
        ("d", "open", 50),
        ("e", "open", 1000),
    ])
    hist = compute_histogram(deltas, "open")
    total = sum(b[2] for b in hist)
    assert total == 5


def test_histogram_filters_by_event_type():
    deltas = _make_deltas([
        ("a", "open", 5),
        ("b", "click", 5),
    ])
    open_hist = compute_histogram(deltas, "open")
    click_hist = compute_histogram(deltas, "click")
    assert sum(b[2] for b in open_hist) == 1
    assert sum(b[2] for b in click_hist) == 1


def test_histogram_bin_edges_are_in_order():
    edges = HISTOGRAM_BIN_EDGES
    assert edges == sorted(edges)
    assert edges[0] > 0  # always positive (we filter Δt < 0)


# ----------------------------------------------------------------------
# Inflection-point detection
# ----------------------------------------------------------------------

def test_find_inflection_returns_default_on_empty():
    assert find_inflection_point([], "open", default=42.0) == 42.0


def test_find_inflection_detects_bimodal_trough():
    # Build a clearly bimodal distribution: lots of bots in 0–10s,
    # nothing in 10s–10min, lots of humans in 10min–24h.
    deltas = []
    for i in range(200):
        deltas.append(EventDelta(f"bot{i}", "open", 1 + i % 5))
    for i in range(200):
        deltas.append(EventDelta(f"human{i}", "open", 1800 + i * 60))
    # Trough sits in the gap between bins covering [10, 30, 60, 120, 300, 600).
    tau = find_inflection_point(deltas, "open", default=999.0)
    # The detected trough should be somewhere in the seconds-to-minutes range,
    # well below the human peak and above the bot peak.
    assert 10 <= tau <= 600


def test_find_inflection_falls_back_when_monotonic():
    # All events in the human peak, no bot peak — no trough.
    deltas = [EventDelta(f"h{i}", "open", 1800 + i * 60) for i in range(100)]
    tau = find_inflection_point(deltas, "open", default=60.0)
    assert tau == 60.0  # heuristic falls back to the default


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def test_format_duration():
    assert format_duration(0) == "0 s"
    assert format_duration(45) == "45 s"
    assert format_duration(60) == "1 min"
    assert format_duration(90) == "1.5 min"
    assert format_duration(3600) == "1 hr"
    assert format_duration(5400) == "1.5 hr"
    assert format_duration(86400) == "1.0 d"


def test_closest_tau_index_picks_nearest():
    # 0 is at index 0, 60 is in TAU_VALUES_SECONDS.
    assert closest_tau_index(0) == TAU_VALUES_SECONDS.index(0)
    assert closest_tau_index(60) == TAU_VALUES_SECONDS.index(60)
    # 50 is closer to 45 than to 60? Both are 5 and 10 away — bisect breaks tie.
    idx = closest_tau_index(50)
    assert TAU_VALUES_SECONDS[idx] in (45, 60)


# ----------------------------------------------------------------------
# Integration: get_event_deltas against a populated SQLite DB
# ----------------------------------------------------------------------

def test_get_event_deltas_computes_seconds_correctly(in_memory_db):
    conn = in_memory_db
    conn.execute(
        "INSERT INTO batches (id, source_system, ingested_at, record_count) "
        "VALUES (1, 'test', '2026-04-23T00:00:00Z', 0)"
    )
    conn.execute(
        "INSERT INTO sends (batch_id, source_campaign_id, recipient_hash, delivered_at) "
        "VALUES (1, 'C1', 'r1', '2026-04-23T10:00:00Z')"
    )
    conn.execute(
        "INSERT INTO events (batch_id, source_campaign_id, recipient_hash, event_type, event_timestamp) "
        "VALUES (1, 'C1', 'r1', 'open', '2026-04-23T10:00:30Z')"
    )
    conn.execute(
        "INSERT INTO events (batch_id, source_campaign_id, recipient_hash, event_type, event_timestamp, link_url) "
        "VALUES (1, 'C1', 'r1', 'click', '2026-04-23T10:05:00Z', 'https://example.com/')"
    )
    conn.commit()

    deltas = get_event_deltas(conn, 1)
    by_type = {d.event_type: d.delta_seconds for d in deltas}
    assert by_type["open"] == pytest.approx(30, abs=0.5)
    assert by_type["click"] == pytest.approx(300, abs=0.5)


def test_get_event_deltas_skips_negative_deltas(in_memory_db):
    conn = in_memory_db
    conn.execute(
        "INSERT INTO batches (id, source_system, ingested_at, record_count) "
        "VALUES (1, 'test', '2026-04-23T00:00:00Z', 0)"
    )
    conn.execute(
        "INSERT INTO sends (batch_id, source_campaign_id, recipient_hash, delivered_at) "
        "VALUES (1, 'C1', 'r1', '2026-04-23T10:00:00Z')"
    )
    # Event timestamp BEFORE delivery — clock skew or measurement error.
    conn.execute(
        "INSERT INTO events (batch_id, source_campaign_id, recipient_hash, event_type, event_timestamp) "
        "VALUES (1, 'C1', 'r1', 'open', '2026-04-23T09:59:00Z')"
    )
    conn.commit()
    assert get_event_deltas(conn, 1) == []
