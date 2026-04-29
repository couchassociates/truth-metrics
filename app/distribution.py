"""Time-from-send distribution analysis.

This module is the methodology layer of the Email Engagement Analyzer. The
underlying observation: bot/scanner activity clusters near send time, while
human activity disperses over hours-to-days. Plotting the events-per-second
curve against time-from-send reveals a (typically bimodal) distribution with
a trough between the bot peak and the human peak. The trough is the
**inflection point** ``t*`` — the threshold below which events are
predominantly non-human.

This module exposes:

- :func:`get_event_deltas` — per-event Δt from the SQLite store.
- :func:`compute_histogram` — log-binned histogram for the chart.
- :func:`truth_curve` — open/click rate as a function of the filter threshold τ.
- :func:`find_inflection_point` — a defensible heuristic for ``t*``.

The truth curve is the data behind the dashboard's interactive slider:
sliding τ left-to-right shows the user how the reported metric collapses as
suspected NHI events get filtered out.
"""
from __future__ import annotations

import bisect
import math
import sqlite3
from dataclasses import dataclass


# Log-spaced threshold values used for both the dashboard slider and the
# truth-curve chart. Dense in the seconds-to-minutes range where the bot/human
# transition lives, sparse beyond. Always starts at 0 (= reported metric).
TAU_VALUES_SECONDS: list[int] = [
    0, 1, 2, 3, 5, 8, 10, 15, 20, 30, 45, 60, 90, 120, 180, 240, 300, 420, 600,
    900, 1200, 1800, 2700, 3600, 5400, 7200, 10800, 14400, 21600, 43200, 86400,
    172800, 604800,
]


# Histogram bin edges in seconds. Log-ish spacing; the early bins are tight
# because that's where the bot peak sits.
HISTOGRAM_BIN_EDGES: list[float] = [
    0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600, 7200, 14400, 43200, 86400,
]


@dataclass(frozen=True)
class EventDelta:
    recipient_hash: str
    event_type: str   # 'open' | 'click'
    delta_seconds: float


# ---------------------------------------------------------------------------
# Pulling Δt from the database
# ---------------------------------------------------------------------------

def get_event_deltas(conn: sqlite3.Connection, batch_id: int) -> list[EventDelta]:
    """Return Δt = (event_timestamp − delivered_at) for every event in the batch.

    Events without a corresponding ``sends`` row (no recorded delivery) are
    skipped — we have no anchor point for their Δt. Events with a negative Δt
    (clock skew between ESP and tracking subsystem) are also skipped because
    they represent measurement error, not pre-send activity.
    """
    rows = conn.execute(
        """
        SELECT
            e.recipient_hash,
            e.event_type,
            (julianday(e.event_timestamp) - julianday(s.delivered_at)) * 86400.0
        FROM events e
        JOIN sends s
          ON e.batch_id = s.batch_id
         AND e.source_campaign_id = s.source_campaign_id
         AND e.recipient_hash = s.recipient_hash
        WHERE e.batch_id = ?
          AND s.delivered_at IS NOT NULL
        """,
        (batch_id,),
    ).fetchall()

    return [
        EventDelta(r[0], r[1], float(r[2]))
        for r in rows
        if r[2] is not None and r[2] >= 0
    ]


# ---------------------------------------------------------------------------
# Histogram (used by the chart)
# ---------------------------------------------------------------------------

def compute_histogram(
    deltas: list[EventDelta],
    event_type: str,
) -> list[tuple[float, float, int]]:
    """Bin Δt for the requested event type into log-spaced bins.

    Returns ``[(low_seconds, high_seconds, count), ...]`` in ascending order.
    Events with Δt outside the covered range (≥ 1 week) fall into the last bin.
    """
    edges = HISTOGRAM_BIN_EDGES
    counts = [0] * (len(edges) - 1)
    for d in deltas:
        if d.event_type != event_type:
            continue
        if d.delta_seconds < edges[0]:
            counts[0] += 1
            continue
        for i in range(len(edges) - 1):
            if edges[i] <= d.delta_seconds < edges[i + 1]:
                counts[i] += 1
                break
        else:
            counts[-1] += 1
    return [(edges[i], edges[i + 1], counts[i]) for i in range(len(edges) - 1)]


# ---------------------------------------------------------------------------
# Truth curve — rate as a function of the threshold τ
# ---------------------------------------------------------------------------

def per_recipient_max_delta(
    deltas: list[EventDelta],
    event_type: str,
) -> list[float]:
    """For each recipient with at least one event of the given type, return their MAX Δt.

    A recipient survives the τ filter if they have **any** event with Δt > τ —
    equivalently, their latest event clears the threshold. So the right
    aggregate is per-recipient max.
    """
    by_recipient: dict[str, float] = {}
    for d in deltas:
        if d.event_type != event_type:
            continue
        prior = by_recipient.get(d.recipient_hash)
        if prior is None or d.delta_seconds > prior:
            by_recipient[d.recipient_hash] = d.delta_seconds
    return list(by_recipient.values())


def truth_curve(
    deltas: list[EventDelta],
    total_sends: int,
    event_type: str,
) -> list[dict]:
    """Rate as a function of threshold τ.

    Returns ``[{"tau": int, "count": int, "rate": float}, ...]`` for each τ in
    :data:`TAU_VALUES_SECONDS`. ``count`` is unique recipients whose max Δt > τ;
    ``rate`` is ``count / total_sends`` (the column the dashboard plots).

    At τ=0 this collapses to the reported unique-rate. As τ increases, rate
    monotonically decreases.
    """
    max_deltas = sorted(per_recipient_max_delta(deltas, event_type))
    n = len(max_deltas)
    rows: list[dict] = []
    for tau in TAU_VALUES_SECONDS:
        # bisect_right finds insertion point for tau among <= entries; everything
        # to the right has max_delta > tau and survives the filter.
        idx = bisect.bisect_right(max_deltas, float(tau))
        count = n - idx
        rate = count / total_sends if total_sends > 0 else 0.0
        rows.append({"tau": int(tau), "count": int(count), "rate": rate})
    return rows


# ---------------------------------------------------------------------------
# Inflection-point detection (heuristic)
# ---------------------------------------------------------------------------

def find_inflection_point(
    deltas: list[EventDelta],
    event_type: str,
    default: float = 60.0,
    trough_floor_ratio: float = 0.5,
) -> float:
    """Find the bot/human boundary in the Δt distribution.

    Approach: build log-spaced density bins (events per log-second) for the
    chosen event type. Walk left-to-right keeping track of the highest density
    seen so far. The inflection is the **first local minimum** that:

    - Is a strict valley between two adjacent bins (left and right neighbors are higher).
    - Has density at most ``trough_floor_ratio × max_so_far`` — confirming it's a
      real trough, not an artefact of low-volume bins.

    Returns the trough's right edge in seconds. Falls back to ``default`` if no
    qualifying valley is found (very low-volume campaign, monotonic decay,
    or an unexpectedly flat distribution).

    The default is conservative on purpose: 60 seconds for opens, ~5 seconds
    for clicks (callers pass their own default). Better to under-filter than to
    over-promise discrimination on data that doesn't support it.
    """
    edges = [1.0, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600, 7200, 14400, 43200, 86400]
    densities = []
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        count = sum(
            1
            for d in deltas
            if d.event_type == event_type and lo <= d.delta_seconds < hi
        )
        log_width = math.log(hi / lo)
        densities.append(count / log_width if log_width > 0 else 0.0)

    if not any(densities):
        return default

    # Walk left-to-right. Track the highest density seen so far. The first bin
    # whose density drops below ``trough_floor_ratio × max_so_far`` is a
    # candidate trough — but we only return it if there's a *recovery peak*
    # ahead (another bin with density ≥ trough_floor_ratio × max_so_far). That
    # recovery requirement is what distinguishes a real bimodal trough from a
    # simple tail-of-decay.
    max_so_far = 0.0
    for i in range(len(densities) - 1):
        if densities[i] > max_so_far:
            max_so_far = densities[i]
            continue
        if max_so_far <= 0:
            continue
        if densities[i] < max_so_far * trough_floor_ratio:
            remaining = densities[i + 1:]
            if remaining and max(remaining) >= max_so_far * trough_floor_ratio:
                return float(edges[i + 1])
            return default
    return default


# ---------------------------------------------------------------------------
# Helpers used by the template
# ---------------------------------------------------------------------------

def format_duration(seconds: float) -> str:
    """Compact human-readable duration. Used by the template + JS."""
    if seconds < 1:
        return "0 s"
    if seconds < 60:
        return f"{int(seconds)} s"
    if seconds < 3600:
        return f"{seconds / 60:.0f} min" if seconds % 60 == 0 else f"{seconds / 60:.1f} min"
    if seconds < 86400:
        return f"{seconds / 3600:.0f} hr" if seconds % 3600 == 0 else f"{seconds / 3600:.1f} hr"
    return f"{seconds / 86400:.1f} d"


def closest_tau_index(tau_seconds: float) -> int:
    """The index in TAU_VALUES_SECONDS closest to the given τ.

    Used to position the slider at the calculated inflection point on first load.
    """
    distances = [abs(tau_seconds - t) for t in TAU_VALUES_SECONDS]
    return distances.index(min(distances))
