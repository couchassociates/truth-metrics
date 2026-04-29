# Truth Metrics — Email Engagement Analyzer

A local analytics tool that pulls event-level email activity from Email Service Providers, normalizes it into a single canonical format, and reveals what your reported open and click rates look like once secure-email-gateway scans, AI-agent fetches, and other non-human interactions are filtered out.

> **Most reported email engagement is wrong on purpose.** Your ESP knows the events are mostly bots — it just doesn't tell you which ones. This tool plots the time-from-send distribution per campaign, calculates the inflection point where bot activity yields to human activity, and shows you the Reported metric next to the filtered Truth metric, side by side.

![Distribution dashboard](screenshots/distribution-dashboard.png)

## Why this exists

Email open and click rates are corrupted by three trends, none of which are reversing:

- **Privacy proxies** — Apple Mail Privacy Protection now accounts for 50–60% of recorded email opens globally.
- **Secure Email Gateways** — Microsoft Defender SafeLinks, Proofpoint URL Defense, Mimecast URL Protect, Barracuda. Industry research puts non-human B2B clicks at 20–80% of the total.
- **AI agents and agentic browsers** — ChatGPT, Claude, Perplexity Comet, ChatGPT Atlas. Industry-wide, agentic-browser traffic has grown 6,900% since July 2025.

The result is that A/B tests can't reliably pick winners and pipeline contribution from email becomes a trailing metric with no upstream signal to tune against. Truth Metrics is a methodology-first attempt to reclaim that signal.

## What it does

1. **Pulls event-level data from your ESP.** Live mode is implemented for Oracle Eloqua's Bulk API. Adobe Marketo and Mailchimp are scaffolded with realistic mock fixtures (live mode coming as we get sandbox access).
2. **Normalizes everything into one schema** — batches, campaigns, sends, events. Recipients are stored as SHA-256 hashes; raw emails are never persisted.
3. **Computes a per-campaign inflection point** — the time-from-send threshold below which engagement is predominantly non-human. Uses log-spaced density bins with a recovery-peak validity check.
4. **Renders a dashboard** at `http://127.0.0.1:5858` showing Reported metrics next to Truth metrics, with histograms of the Δt distribution, a decay curve, and a slider for adjusting the threshold manually.

## Quickstart

Requires Python 3.11 or later.

```bash
git clone https://github.com/couchassociates/truth-metrics.git
cd truth-metrics
start.bat              # Windows
./start.sh             # macOS / Linux
```

The startup script:

1. Creates a local Python virtual environment (`.venv/`).
2. Installs dependencies from `requirements.txt`.
3. Copies `app/db/template.db` → `data/working.db` (the working database is gitignored; delete it to reset state).
4. Starts the dashboard server at `http://127.0.0.1:5858` and opens your browser.

Then add an ESP connection from the **Connections** page — or check **Use mock data** to explore the dashboard with bundled fixtures (Eloqua, Marketo, and Mailchimp all ship with realistic sample data).

## Run the demo without an ESP

Want to see the dashboard with realistic data before connecting your own ESP?

1. Connections → Mailchimp → Add
2. Display name: `demo`
3. API key: anything (mock mode ignores it)
4. **Mock scenario:** type `heavy-bot`
5. **Use mock data:** check it
6. Save → Pull data

You'll see ~12,000 sends across 3 promotional campaigns with a reported open rate of ~82% — and a truth-metric open rate of ~50% once filtered. The 30-percentage-point gap is the bot floor.

## Repository structure

```
truth-metrics/
├── README.md                    — this file
├── LICENSE                      — MIT
├── .gitignore
├── requirements.txt
├── start.bat / start.sh         — startup scripts
├── screenshots/                 — dashboard screenshots
├── scripts/
│   ├── build_template_db.py     — rebuilds app/db/template.db from schema.sql
│   └── generate_mock_data.py    — regenerates the bundled mock fixtures
├── app/
│   ├── server.py                — Flask app + routes
│   ├── database.py              — SQLite connection helper
│   ├── metrics.py               — open rate / CTR / CTOR computation
│   ├── distribution.py          — Δt analysis, inflection-point detection
│   ├── db/
│   │   ├── schema.sql           — canonical schema (source of truth)
│   │   └── template.db          — pre-built empty SQLite, ~76 KB
│   └── dashboard/
│       ├── templates/           — Jinja2 HTML
│       └── static/              — Inter + minimal CSS, no JS framework
├── connectors/
│   ├── _base/base.py            — BaseConnector + canonical schema dataclasses
│   ├── eloqua/                  — live API via Bulk API + mock fixtures
│   ├── marketo/                 — mock-only (live scaffolded)
│   └── mailchimp/               — mock-only with default + heavy-bot scenarios
└── data/
    └── working.db               — runtime DB, GITIGNORED
```

## Canonical data model

Every connector targets the same five tables (full schema in `app/db/schema.sql`):

- **batches** — one row per connector run.
- **campaigns** — one row per send (per batch).
- **sends** — one row per recipient-per-campaign (with delivery timestamp).
- **events** — one row per open or click event (with user agent, IP, link URL).
- **connections** — ESP API credentials (working.db only — never committed).

Adding a new ESP connector is a matter of subclassing `BaseConnector`, declaring credential fields, and translating the ESP's API response into `CampaignRecord` / `SendRecord` / `EventRecord` instances. The framework handles hashing, batch bookkeeping, persistence, and metric computation.

## Methodology in one paragraph

For each campaign in a batch, compute Δt (time-from-send) for every open and click event. Bin the events into log-spaced density buckets. Walk left-to-right tracking the maximum density seen so far; the first bin whose density drops below 50% of that maximum AND is followed by a recovery peak (another bin reaching ≥50% of the max) is the inflection point — the boundary between the bot peak near zero and the human peak in the minutes-to-hours range. The bimodal shape is the methodology's load-bearing pattern; the dashboard's histogram makes it visually obvious whether your data has it.

Filter events at the inflection threshold and recompute open rate and click-through rate using the surviving recipients. The gap between Reported and filtered (the **Inflation Index**) is the metric your A/B tests should be using.

## Security and privacy

- **No raw email addresses are ever persisted.** `recipient_hash = SHA-256(lowercased_email + per-batch-salt)`. The salt is fresh per batch — same recipient hashes to different values across batches by design.
- **Credentials are stored in `data/working.db`** in plaintext JSON. `working.db` is gitignored and never leaves your machine. For shared or multi-user deployments, wrap the working directory with OS-level filesystem encryption.
- **No telemetry, no callbacks, no analytics.** The tool makes outbound API calls to ESPs only when you explicitly trigger a pull.

## Status

Pre-1.0. Active development. The methodology layer is implemented; cross-source reconciliation with web analytics is the next major work area. The repo is the reference implementation for the Truth Metrics methodology — feedback, issues, and pull requests are welcome.

For background, context, and the underlying research: <https://couch.associates/your-email-team-is-flying-blind/>

## License

MIT — see `LICENSE`.

---

Maintained by [Couch & Associates](https://couch.associates) — a marketing-technology consultancy founded in 2007.
