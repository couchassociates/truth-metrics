"""Generate realistic mock data fixtures for each connector.

Three personas, each writing into the corresponding connector's ``mock/`` folder:

- **Eloqua** — B2B SaaS demand-generation. Heavy Secure Email Gateway exposure,
  ~25–45% non-human clicks, MPP exposure low (corporate Outlook).
- **Marketo** — B2B nurture / lifecycle. Moderate SEG exposure (~15–30% NHI),
  smaller list size, longer engagement window.
- **Mailchimp** — consumer newsletter. Low SEG exposure, high MPP inflation
  (~50% of opens are MPP prefetches), low CTR, high unique-open rate.

Run from the analyzer/ directory:

    python scripts/generate_mock_data.py

The script is deterministic (fixed seed) so re-runs produce the same fixtures.
The output JSON files are committed to the repo so users don't have to run the
generator themselves — but if you change the personas or want different data,
re-run and re-commit.
"""
from __future__ import annotations

import json
import random
import string
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 4, 27, 12, 0, tzinfo=timezone.utc)  # Anchor for "today"
RANDOM_SEED = 42

# ---------------------------------------------------------------------------
# Recipient pools
# ---------------------------------------------------------------------------

FIRST_NAMES = [
    "alex", "morgan", "sam", "jordan", "taylor", "riley", "casey", "avery",
    "drew", "quinn", "harper", "rowan", "blake", "jamie", "sage", "dana",
    "robin", "kai", "skyler", "reese", "marlowe", "ellis", "hayden", "logan",
    "jules", "emerson", "ari", "wren", "shay", "frankie", "indigo", "river",
]
LAST_NAMES = [
    "carter", "patel", "nguyen", "lopez", "walsh", "okafor", "tanaka",
    "brennan", "moreno", "kim", "schmidt", "berman", "ortiz", "novak",
    "fischer", "delgado", "haines", "santos", "becker", "khan",
]
B2B_DOMAINS = [
    "acme-corp.com", "globex-industries.com", "northern-supply.com",
    "ridgeway-systems.com", "vantage-analytics.io", "polaris-software.com",
    "brightpath.dev", "axiomdata.co", "kestrel-tech.io", "cobalt-labs.ai",
    "redbridge.work", "atlasframe.com", "lakefront.app", "tidewater.io",
    "ironclad-systems.com", "bayhill.io",
]
CONSUMER_DOMAINS = [
    "gmail.com", "outlook.com", "yahoo.com", "icloud.com", "hotmail.com",
    "proton.me", "fastmail.com", "live.com",
]


def _build_recipient_pool(domain_pool: list[str], size: int) -> list[str]:
    rng = random.Random(RANDOM_SEED + hash("pool") + size)
    seen: set[str] = set()
    while len(seen) < size:
        first = rng.choice(FIRST_NAMES)
        last = rng.choice(LAST_NAMES)
        domain = rng.choice(domain_pool)
        sep = rng.choice([".", "_", ""])
        suffix = "" if rng.random() > 0.2 else str(rng.randint(1, 99))
        seen.add(f"{first}{sep}{last}{suffix}@{domain}")
    return sorted(seen)


# ---------------------------------------------------------------------------
# User-agent + IP pools
# ---------------------------------------------------------------------------

HUMAN_UAS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_2) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (iPad; CPU OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_2) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0 Safari/537.36",
]
SEG_BOT_UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Proofpoint URL Defense Scanner",
    "Mozilla/5.0 (compatible; Mimecast-Link-Scanner; +https://www.mimecast.com)",
    "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/534+ (KHTML, like Gecko) BingPreview/1.0b",
    "Microsoft Defender SafeLinks Engine",
    "Mozilla/5.0 (compatible; Barracuda-LinkProtect/2.0)",
]
AI_AGENT_UAS = [
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; GPTBot/1.2; +https://openai.com/gptbot",
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ClaudeBot/1.0; +claude.ai/bot",
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; PerplexityBot/1.0; +perplexity.ai/perplexitybot",
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/2.0; +https://openai.com/bot",
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; Meta-ExternalAgent/1.0; +https://meta.com/bot",
]
APPLE_MPP_UAS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko)",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_2) AppleWebKit/605.1.15 (KHTML, like Gecko)",
]
UNFURL_BOT_UAS = [
    "Slackbot-LinkExpanding 1.0 (+https://api.slack.com/robots)",
    "facebookexternalhit/1.1",
    "LinkedInBot/1.0 (compatible; Mozilla/5.0)",
]


def _seg_ip(rng: random.Random) -> str:
    """Datacenter-ish IP suggesting a corporate scanner."""
    blocks = [(40, 94), (67, 231), (91, 220), (208, 65), (52, 18)]
    a, b = rng.choice(blocks)
    return f"{a}.{b}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"


def _ai_ip(rng: random.Random) -> str:
    """Cloud-hosted AI provider IP."""
    blocks = [(20, 15), (35, 200), (52, 94), (104, 154)]
    a, b = rng.choice(blocks)
    return f"{a}.{b}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"


def _consumer_ip(rng: random.Random) -> str:
    """Residential-looking IP."""
    blocks = [(73, 12), (98, 123), (108, 174), (24, 97), (174, 54), (45, 30)]
    a, b = rng.choice(blocks)
    return f"{a}.{b}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"


# ---------------------------------------------------------------------------
# Engagement timing
# ---------------------------------------------------------------------------

def _bot_offset_seconds(rng: random.Random) -> int:
    """Most SEG bot scans happen within seconds; some Proofpoint takes minutes."""
    bucket = rng.random()
    if bucket < 0.55:
        return rng.randint(0, 5)              # immediate scanner
    if bucket < 0.85:
        return rng.randint(6, 60)             # delayed scan
    if bucket < 0.97:
        return rng.randint(60, 900)           # 1–15 min — Proofpoint sandbox
    return rng.randint(900, 3600)             # tail — slow re-scan


def _human_offset_seconds(rng: random.Random) -> int:
    """First hour bias, decaying tail through 72 hours."""
    bucket = rng.random()
    if bucket < 0.24:
        return rng.randint(60, 3600)          # first hour
    if bucket < 0.40:
        return rng.randint(3600, 7200)        # second hour
    if bucket < 0.55:
        return rng.randint(7200, 14400)       # 2–4h
    if bucket < 0.78:
        return rng.randint(14400, 86400)      # 4–24h
    if bucket < 0.95:
        return rng.randint(86400, 259200)     # 1–3 days
    return rng.randint(259200, 604800)        # 3–7 days (long tail)


def _mpp_offset_seconds(rng: random.Random) -> int:
    """Apple MPP fires near delivery but Apple batches; low-minutes window."""
    return rng.randint(0, 300)


# ---------------------------------------------------------------------------
# Persona definitions
# ---------------------------------------------------------------------------

@dataclass
class CampaignSpec:
    name: str
    subject_line: str
    days_ago: int
    list_size: int
    open_rate: float                 # fraction of recipients with at least one open
    click_through_of_open: float     # fraction of openers who click
    seg_bot_share: float             # fraction of bot-side opens/clicks from SEGs
    ai_bot_share: float              # fraction of bot-side opens/clicks from AI agents
    mpp_share_of_opens: float        # fraction of opens that are MPP prefetch
    list_consumer: bool = False      # consumer-domain list?

    @property
    def send_time(self) -> datetime:
        """Send between 09:00–17:00 UTC, days_ago days ago."""
        rng = random.Random(RANDOM_SEED + hash(self.name))
        send_dt = NOW - timedelta(days=self.days_ago)
        return send_dt.replace(hour=rng.randint(9, 17), minute=rng.randint(0, 59), second=0, microsecond=0)


# ---------- Eloqua: B2B SaaS demand-generation ----------
ELOQUA_CAMPAIGNS = [
    CampaignSpec("Q1 product roadmap update",            "Q1 product roadmap — what's shipping and when",     days_ago=70, list_size=1800, open_rate=0.34, click_through_of_open=0.22, seg_bot_share=0.55, ai_bot_share=0.10, mpp_share_of_opens=0.12),
    CampaignSpec("March webinar — AI in your data stack",  "Save your spot — March webinar with <Speaker>",     days_ago=58, list_size=1650, open_rate=0.41, click_through_of_open=0.28, seg_bot_share=0.50, ai_bot_share=0.08, mpp_share_of_opens=0.14),
    CampaignSpec("Customer story — Acme reduced spend 38%", "How Acme cut data warehouse spend 38% in 90 days",  days_ago=44, list_size=1700, open_rate=0.31, click_through_of_open=0.18, seg_bot_share=0.58, ai_bot_share=0.12, mpp_share_of_opens=0.10),
    CampaignSpec("Spring promo — enterprise tier",         "Spring promo — 20% off enterprise tier (limited)",  days_ago=33, list_size=2100, open_rate=0.38, click_through_of_open=0.31, seg_bot_share=0.48, ai_bot_share=0.09, mpp_share_of_opens=0.13),
    CampaignSpec("Field guide — deliverability for B2B",   "Field guide — deliverability fundamentals (PDF)",    days_ago=22, list_size=1450, open_rate=0.29, click_through_of_open=0.16, seg_bot_share=0.62, ai_bot_share=0.14, mpp_share_of_opens=0.09),
    CampaignSpec("April webinar replay",                   "Webinar replay — agentic browsers in analytics",     days_ago=14, list_size=1320, open_rate=0.36, click_through_of_open=0.24, seg_bot_share=0.51, ai_bot_share=0.11, mpp_share_of_opens=0.12),
    CampaignSpec("Annual report — what we shipped 2025",   "Our 2025 in review — and what's next",               days_ago=8,  list_size=2050, open_rate=0.40, click_through_of_open=0.19, seg_bot_share=0.49, ai_bot_share=0.10, mpp_share_of_opens=0.15),
    CampaignSpec("Q2 outlook — research preview",          "Sneak peek — our Q2 industry research",              days_ago=2,  list_size=1900, open_rate=0.43, click_through_of_open=0.26, seg_bot_share=0.46, ai_bot_share=0.13, mpp_share_of_opens=0.14),
]

# ---------- Marketo: B2B nurture / lifecycle ----------
MARKETO_CAMPAIGNS = [
    CampaignSpec("Welcome — getting started",              "Welcome to <Brand> — let's set you up",             days_ago=78, list_size=620,  open_rate=0.52, click_through_of_open=0.35, seg_bot_share=0.40, ai_bot_share=0.06, mpp_share_of_opens=0.16),
    CampaignSpec("Step 2 — connect your CRM",              "Next step — connect your CRM (5 min)",              days_ago=72, list_size=580,  open_rate=0.47, click_through_of_open=0.32, seg_bot_share=0.42, ai_bot_share=0.06, mpp_share_of_opens=0.17),
    CampaignSpec("Top 5 articles this month",              "ICYMI — your top 5 reads",                          days_ago=49, list_size=1100, open_rate=0.34, click_through_of_open=0.20, seg_bot_share=0.36, ai_bot_share=0.10, mpp_share_of_opens=0.18),
    CampaignSpec("Quarterly customer briefing",            "Q1 customer briefing — what's new and notable",     days_ago=30, list_size=950,  open_rate=0.39, click_through_of_open=0.18, seg_bot_share=0.38, ai_bot_share=0.08, mpp_share_of_opens=0.19),
    CampaignSpec("Webinar invite — customer journey",      "Customer journey best practices — May 12",          days_ago=18, list_size=860,  open_rate=0.36, click_through_of_open=0.22, seg_bot_share=0.41, ai_bot_share=0.09, mpp_share_of_opens=0.17),
    CampaignSpec("Case study — Northern Supply",           "How Northern Supply doubled MQLs in two quarters",  days_ago=6,  list_size=900,  open_rate=0.32, click_through_of_open=0.17, seg_bot_share=0.39, ai_bot_share=0.11, mpp_share_of_opens=0.18),
]

# ---------- Mailchimp: consumer newsletter ----------
MAILCHIMP_CAMPAIGNS = [
    CampaignSpec("Issue 138 — three things worth reading", "This week — three things worth reading",            days_ago=63, list_size=3400, open_rate=0.55, click_through_of_open=0.08, seg_bot_share=0.10, ai_bot_share=0.05, mpp_share_of_opens=0.55, list_consumer=True),
    CampaignSpec("Issue 142 — weekend edition",            "Weekend edition — links + picks",                   days_ago=42, list_size=3550, open_rate=0.58, click_through_of_open=0.07, seg_bot_share=0.09, ai_bot_share=0.04, mpp_share_of_opens=0.58, list_consumer=True),
    CampaignSpec("Issue 145 — long read on subscriptions", "Long read — the state of subscription media",       days_ago=21, list_size=3700, open_rate=0.51, click_through_of_open=0.11, seg_bot_share=0.11, ai_bot_share=0.06, mpp_share_of_opens=0.54, list_consumer=True),
    CampaignSpec("Issue 148 — industry moves",             "Issue 148 — industry moves and a few links",        days_ago=4,  list_size=3850, open_rate=0.59, click_through_of_open=0.09, seg_bot_share=0.10, ai_bot_share=0.07, mpp_share_of_opens=0.56, list_consumer=True),
]

# ---------- Mailchimp HEAVY-BOT scenario ----------
# A publisher running promotional sends to a list with substantial corporate
# (B2B) leakage — Outlook/Office 365 addresses with full SEG stacks behind
# them. The result: massive near-send bot activity, very inflated reported
# rates, and a dramatic drop when the truth-metric filter is applied.
#
# Knobs cranked: seg_bot_share up to 0.55–0.65 (not 0.05–0.10), ai_bot_share
# up too, mpp_share_of_opens lower (B2B inboxes don't run MPP). Reported open
# rate ~80–90%, truth open rate ~25–35%, inflation ~2.5–3×.
MAILCHIMP_HEAVY_BOT_CAMPAIGNS = [
    CampaignSpec(
        "Promo blast — 48-hour flash sale",
        "Last chance — 48-hour flash sale ends tonight",
        days_ago=18, list_size=4200,
        open_rate=0.85, click_through_of_open=0.45,
        seg_bot_share=0.62, ai_bot_share=0.10, mpp_share_of_opens=0.18,
        list_consumer=False,  # B2B-leaning list — corporate addresses dominate
    ),
    CampaignSpec(
        "Promo blast — exclusive offer",
        "Exclusive offer — opening today only",
        days_ago=11, list_size=4300,
        open_rate=0.88, click_through_of_open=0.48,
        seg_bot_share=0.65, ai_bot_share=0.09, mpp_share_of_opens=0.16,
        list_consumer=False,
    ),
    CampaignSpec(
        "Account verification reminder",
        "Action needed — please verify your account",
        days_ago=5, list_size=4100,
        open_rate=0.82, click_through_of_open=0.41,
        seg_bot_share=0.58, ai_bot_share=0.12, mpp_share_of_opens=0.14,
        list_consumer=False,
    ),
]


# ---------------------------------------------------------------------------
# Event-stream synthesis (persona-agnostic core)
# ---------------------------------------------------------------------------

@dataclass
class SynthEvent:
    """A persona-agnostic representation of one open or click event.

    Per-connector encoders (`_to_eloqua`, etc.) translate this into the API
    shape that connector's mock-mode consumes.
    """
    campaign_name: str
    campaign_id: str
    subject_line: str
    send_timestamp: datetime
    recipient_email: str
    event_type: str  # 'send' | 'open' | 'click'
    event_timestamp: datetime
    user_agent: str | None
    ip_address: str | None
    link_url: str | None


def _synthesize_campaign_events(
    campaign: CampaignSpec,
    campaign_id: str,
    rng: random.Random,
    domain_pool: list[str],
) -> list[SynthEvent]:
    pool = _build_recipient_pool(domain_pool, campaign.list_size)
    rng.shuffle(pool)
    recipients = pool[: campaign.list_size]
    events: list[SynthEvent] = []

    landing = _campaign_landing_url(campaign.name)
    base_send = campaign.send_time

    # Spread sends across the first ~20 seconds (Eloqua/Marketo dispatch in waves).
    for i, email in enumerate(recipients):
        send_ts = base_send + timedelta(seconds=int(i / max(len(recipients) // 20, 1)))
        events.append(SynthEvent(
            campaign_name=campaign.name,
            campaign_id=campaign_id,
            subject_line=campaign.subject_line,
            send_timestamp=base_send,
            recipient_email=email,
            event_type="send",
            event_timestamp=send_ts,
            user_agent=None,
            ip_address=None,
            link_url=None,
        ))

    # Decide which recipients open / click and what kind of agent fires the event.
    n_openers = int(round(campaign.open_rate * campaign.list_size))
    openers = recipients[:n_openers]

    for email in openers:
        # Pick the open's "actor" type.
        roll = rng.random()
        if roll < campaign.mpp_share_of_opens:
            ua = rng.choice(APPLE_MPP_UAS)
            ip = "17.42.100." + str(rng.randint(1, 254))  # Apple proxy range
            offset = _mpp_offset_seconds(rng)
            actor = "mpp"
        elif roll < campaign.mpp_share_of_opens + campaign.seg_bot_share * (1 - campaign.mpp_share_of_opens):
            ua = rng.choice(SEG_BOT_UAS + UNFURL_BOT_UAS)
            ip = _seg_ip(rng)
            offset = _bot_offset_seconds(rng)
            actor = "seg"
        elif roll < campaign.mpp_share_of_opens + (campaign.seg_bot_share + campaign.ai_bot_share) * (1 - campaign.mpp_share_of_opens):
            ua = rng.choice(AI_AGENT_UAS)
            ip = _ai_ip(rng)
            offset = _bot_offset_seconds(rng)
            actor = "ai"
        else:
            ua = rng.choice(HUMAN_UAS)
            ip = _consumer_ip(rng) if campaign.list_consumer else _consumer_ip(rng)
            offset = _human_offset_seconds(rng)
            actor = "human"

        open_ts = base_send + timedelta(seconds=offset)
        events.append(SynthEvent(
            campaign_name=campaign.name,
            campaign_id=campaign_id,
            subject_line=campaign.subject_line,
            send_timestamp=base_send,
            recipient_email=email,
            event_type="open",
            event_timestamp=open_ts,
            user_agent=ua,
            ip_address=ip,
            link_url=None,
        ))

        # Click decision.
        if actor in ("mpp",):
            # MPP doesn't follow click links (image prefetch only).
            continue
        click_prob = campaign.click_through_of_open
        if actor == "seg":
            click_prob = min(0.85, click_prob * 2.5)  # SEGs click everything
        elif actor == "ai":
            click_prob = min(0.6, click_prob * 1.5)
        if rng.random() < click_prob:
            click_offset_extra = rng.randint(1, 60) if actor == "human" else rng.randint(0, 5)
            click_ts = open_ts + timedelta(seconds=click_offset_extra)
            events.append(SynthEvent(
                campaign_name=campaign.name,
                campaign_id=campaign_id,
                subject_line=campaign.subject_line,
                send_timestamp=base_send,
                recipient_email=email,
                event_type="click",
                event_timestamp=click_ts,
                user_agent=ua,
                ip_address=ip,
                link_url=landing,
            ))

    # A small fraction of clicks fire without a prior open (typical SEG signature).
    n_extra_seg_clicks = int(round(campaign.seg_bot_share * campaign.list_size * 0.05))
    for email in recipients[n_openers:n_openers + n_extra_seg_clicks]:
        ua = rng.choice(SEG_BOT_UAS)
        ip = _seg_ip(rng)
        click_ts = base_send + timedelta(seconds=_bot_offset_seconds(rng))
        events.append(SynthEvent(
            campaign_name=campaign.name,
            campaign_id=campaign_id,
            subject_line=campaign.subject_line,
            send_timestamp=base_send,
            recipient_email=email,
            event_type="click",
            event_timestamp=click_ts,
            user_agent=ua,
            ip_address=ip,
            link_url=landing,
        ))

    return events


def _campaign_landing_url(name: str) -> str:
    slug = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return f"https://example.com/{slug[:50]}"


def _iso(dt: datetime) -> str:
    """ISO-8601 UTC string with Z suffix; trims microseconds."""
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------------------
# Per-connector encoders
# ---------------------------------------------------------------------------

def write_eloqua_fixtures() -> None:
    rng = random.Random(RANDOM_SEED + 1)
    out_dir = REPO_ROOT / "connectors" / "eloqua" / "mock"
    campaigns_payload: list[dict] = []
    activities_payload: list[dict] = []

    for idx, spec in enumerate(ELOQUA_CAMPAIGNS):
        campaign_id = 20000 + idx
        campaigns_payload.append({
            "id": campaign_id,
            "name": spec.name,
            "subject": spec.subject_line,
            "sendAt": _iso(spec.send_time),
        })
        events = _synthesize_campaign_events(spec, str(campaign_id), rng, B2B_DOMAINS)
        for e in events:
            row = {
                "activityType": {"send": "EmailSend", "open": "EmailOpen", "click": "EmailClickthrough"}[e.event_type],
                "emailId": campaign_id,
                "emailAddress": e.recipient_email,
                "activityDate": _iso(e.event_timestamp),
            }
            if e.user_agent:
                row["userAgent"] = e.user_agent
            if e.ip_address:
                row["ipAddress"] = e.ip_address
            if e.event_type == "click":
                row["targetUrl"] = e.link_url
            activities_payload.append(row)

    (out_dir / "campaigns.json").write_text(json.dumps(campaigns_payload, indent=2), encoding="utf-8")
    (out_dir / "activities.json").write_text(json.dumps(activities_payload, indent=2), encoding="utf-8")
    print(f"Wrote Eloqua: {len(campaigns_payload)} campaigns, {len(activities_payload)} activities")


def write_marketo_fixtures() -> None:
    rng = random.Random(RANDOM_SEED + 2)
    out_dir = REPO_ROOT / "connectors" / "marketo" / "mock"
    payload: list[dict] = []

    for idx, spec in enumerate(MARKETO_CAMPAIGNS):
        campaign_id = f"MKT-2026-{idx + 100:03d}"
        events = _synthesize_campaign_events(spec, campaign_id, rng, B2B_DOMAINS)
        for e in events:
            type_id = {"send": 6, "open": 10, "click": 11}[e.event_type]
            row = {
                "activityTypeId": type_id,
                "campaignId": campaign_id,
                "campaignName": spec.name,
                "subject": spec.subject_line,
                "campaignSendAt": _iso(spec.send_time),
                "leadEmail": e.recipient_email,
                "activityDate": _iso(e.event_timestamp),
            }
            if e.user_agent:
                row["userAgent"] = e.user_agent
            if e.ip_address:
                row["ipAddress"] = e.ip_address
            if e.event_type == "click":
                row["webpageUrl"] = e.link_url
            payload.append(row)

    (out_dir / "activities.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote Marketo: {len(MARKETO_CAMPAIGNS)} campaigns, {len(payload)} activities")


def _write_mailchimp_scenario(
    campaigns: list[CampaignSpec],
    *,
    rng: random.Random,
    domain_pool: list[str],
    out_dir: Path,
    campaigns_filename: str,
    activity_filename: str,
    id_prefix: str,
    scenario_label: str,
) -> None:
    campaigns_payload: list[dict] = []
    members: dict[tuple[str, str], dict] = {}

    for idx, spec in enumerate(campaigns):
        campaign_id = f"{id_prefix}{idx + 100:03d}"
        campaigns_payload.append({
            "id": campaign_id,
            "send_time": _iso(spec.send_time),
            "settings": {
                "title": spec.name,
                "subject_line": spec.subject_line,
            },
        })
        events = _synthesize_campaign_events(spec, campaign_id, rng, domain_pool)
        for e in events:
            key = (campaign_id, e.recipient_email)
            if key not in members:
                members[key] = {
                    "campaign_id": campaign_id,
                    "email_address": e.recipient_email,
                    "sent_at": _iso(e.send_timestamp),
                    "activity": [],
                }
            if e.event_type == "send":
                continue
            entry: dict = {"action": e.event_type, "timestamp": _iso(e.event_timestamp)}
            if e.ip_address:
                entry["ip"] = e.ip_address
            if e.event_type == "click":
                entry["url"] = e.link_url
            members[key]["activity"].append(entry)

    activity_payload = list(members.values())
    (out_dir / campaigns_filename).write_text(json.dumps(campaigns_payload, indent=2), encoding="utf-8")
    (out_dir / activity_filename).write_text(json.dumps(activity_payload, indent=2), encoding="utf-8")
    print(f"Wrote Mailchimp [{scenario_label}]: {len(campaigns_payload)} campaigns, {len(activity_payload)} member rows")


def write_mailchimp_fixtures() -> None:
    out_dir = REPO_ROOT / "connectors" / "mailchimp" / "mock"

    # Default scenario: consumer-newsletter persona.
    _write_mailchimp_scenario(
        MAILCHIMP_CAMPAIGNS,
        rng=random.Random(RANDOM_SEED + 3),
        domain_pool=CONSUMER_DOMAINS,
        out_dir=out_dir,
        campaigns_filename="campaigns.json",
        activity_filename="email-activity.json",
        id_prefix="mc-26",
        scenario_label="default",
    )

    # Heavy-bot scenario: B2B-leaning list, promotional sends, dramatic NHI.
    _write_mailchimp_scenario(
        MAILCHIMP_HEAVY_BOT_CAMPAIGNS,
        rng=random.Random(RANDOM_SEED + 4),
        domain_pool=B2B_DOMAINS,
        out_dir=out_dir,
        campaigns_filename="heavy-bot-campaigns.json",
        activity_filename="heavy-bot-email-activity.json",
        id_prefix="mc-26HB",
        scenario_label="heavy-bot",
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    write_eloqua_fixtures()
    write_marketo_fixtures()
    write_mailchimp_fixtures()
    print("Done.")


if __name__ == "__main__":
    main()
