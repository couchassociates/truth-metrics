# Metrics

This page documents exactly what the dashboard computes and how.

## Definitions

All three rates are computed from **unique recipient counts**, matching the industry convention for "unique open rate" and "unique click rate" as reported by Mailchimp, HubSpot, Klaviyo, Braze, and most other ESPs.

| Metric | Formula | Notes |
| --- | --- | --- |
| **Sends** | `COUNT(DISTINCT recipient_hash)` over `sends` | Unique recipients who had a send event in the batch/campaign. |
| **Unique opens** | `COUNT(DISTINCT recipient_hash)` over `events` WHERE `event_type = 'open'` | Unique recipients with at least one open event. |
| **Unique clicks** | `COUNT(DISTINCT recipient_hash)` over `events` WHERE `event_type = 'click'` | Unique recipients with at least one click event. |
| **Open rate** | `unique_opens / sends` | Displays `—` if sends == 0. |
| **Click-through rate (CTR)** | `unique_clicks / sends` | Displays `—` if sends == 0. |
| **Click-to-open rate (CTOR)** | `unique_clicks / unique_opens` | Displays `—` if unique_opens == 0. |

## What the dashboard currently does not compute

Out of scope for v1 — these are the pieces the broader Email Engagement Analyzer methodology will eventually add, but the v1 tool only reports what the ESPs reported:

- Time-from-send distributions (Δt histograms).
- Bot / human / SEG / AI-agent classification per event.
- Cross-source reconciliation with web analytics sessions.
- Changepoint detection or "real open rate" / "human click rate" adjustments.

## Why unique rather than raw

Raw event counts over-count by design (a scanner that fires the open pixel five times shows as five opens). The "unique opens" convention collapses per-recipient duplicates, which is what most ESPs report in their default dashboards. Computing on the same basis as the source ESP lets Analyzer users reconcile line-by-line against their ESP's own UI — a precondition for trusting anything further Analyzer does on top.

Raw event counts are still available by querying the database directly (`SELECT COUNT(*) FROM events WHERE batch_id = ? AND event_type = 'open'`); they're just not the default dashboard surface.

## Edge cases

- **Send with no delivery.** A `sends` row with `delivered_at = NULL` still counts as a send. Delivery success isn't a precondition for the "sent" denominator — the campaign was dispatched, regardless of what happened next. If a future revision wants deliverability-adjusted rates, add a `delivered_rate` column computed separately.
- **Click without a matching open.** The open/click events are independent. A click event for a recipient without an open event is still counted — we don't synthesize an implicit open. (The click-before-open pattern is a strong NHI indicator but out of scope for v1 reporting.)
- **Same recipient in two campaigns in one batch.** Counted in both. Sends, opens, and clicks are all per-campaign-per-recipient. The batch-level unique counts use `DISTINCT recipient_hash`, which deduplicates across campaigns — matching the standard "unique audience reached" semantics. Per-campaign rates don't have this collision because the query is scoped by `source_campaign_id`.
