"""Mailchimp connector — mock-only in v1.

Mailchimp's Marketing API v3 provides campaign reports and per-member activity:

- ``GET /campaigns``                              — campaign metadata
- ``GET /reports/{campaign_id}/email-activity``   — per-recipient open/click events
- ``GET /reports/{campaign_id}/sent-to``          — per-recipient delivery status

Docs: https://mailchimp.com/developer/marketing/api/

Auth is API-key Basic auth. The data-center prefix (e.g. ``us19``) is embedded
in the key after the hyphen; the request base URL follows from it.

v1 status: mock-only. Populate ``_fetch_live()`` when we have a Mailchimp
account to test against.
"""
from __future__ import annotations

import json
from pathlib import Path

from .._base.base import (
    BaseConnector,
    BatchPayload,
    CampaignRecord,
    CredentialField,
    EventRecord,
    SendRecord,
)


CONNECTOR_DIR = Path(__file__).resolve().parent


class MailchimpConnector(BaseConnector):
    SOURCE_SYSTEM = "mailchimp"
    LABEL = "Mailchimp"

    CREDENTIAL_FIELDS = [
        CredentialField(
            name="api_key",
            label="API key",
            input_type="password",
            help_text="Mailchimp API keys have the form '<key>-<dc>' (e.g. 'abc123-us19').",
        ),
        CredentialField(
            name="lookback_days",
            label="Lookback window (days)",
            placeholder="30",
            required=False,
        ),
        CredentialField(
            name="scenario",
            label="Mock scenario",
            placeholder="default",
            required=False,
            help_text=(
                "Mock-mode only. Leave blank for the default newsletter persona. "
                "Type 'heavy-bot' for a high-pollution scenario with dramatic "
                "near-send bot activity — useful for demonstrating truth-metric "
                "filtering. Ignored in live mode."
            ),
        ),
    ]

    # Map of scenario key → (campaigns_file, activity_file). The default
    # scenario uses the unprefixed names so existing tests and pulls keep working.
    _SCENARIO_FIXTURES = {
        "default":   ("campaigns.json",            "email-activity.json"),
        "heavy-bot": ("heavy-bot-campaigns.json",  "heavy-bot-email-activity.json"),
    }

    def fetch_batch(self) -> BatchPayload:
        if self.use_mock:
            return self._fetch_mock()
        raise NotImplementedError(
            "Live Mailchimp fetch is not yet implemented. Use mock mode. "
            "See docs/connectors/mailchimp.md for the planned API sequence."
        )

    def _fetch_mock(self) -> BatchPayload:
        scenario = (self.credentials.get("scenario") or "default").strip() or "default"
        if scenario not in self._SCENARIO_FIXTURES:
            available = ", ".join(sorted(self._SCENARIO_FIXTURES))
            raise FileNotFoundError(
                f"Unknown Mailchimp mock scenario {scenario!r}. "
                f"Available scenarios: {available}."
            )
        campaigns_file, activity_file = self._SCENARIO_FIXTURES[scenario]
        campaigns = _load_mock(campaigns_file)
        activities = _load_mock(activity_file)

        payload = BatchPayload(notes=f"Mock data — Mailchimp '{scenario}' scenario.")

        for c in campaigns:
            payload.campaigns.append(
                CampaignRecord(
                    source_campaign_id=c["id"],
                    name=c.get("settings", {}).get("title") or c.get("settings", {}).get("subject_line"),
                    subject_line=c.get("settings", {}).get("subject_line"),
                    send_timestamp=c.get("send_time"),
                )
            )

        for member in activities:
            campaign_id = member["campaign_id"]
            email = member["email_address"]

            # A 'sent' marker is implied by presence in the campaign's member list,
            # even if no granular send activity row exists.
            payload.sends.append(
                SendRecord(
                    source_campaign_id=campaign_id,
                    recipient_email=email,
                    delivered_at=member.get("sent_at"),
                )
            )

            for activity in member.get("activity", []):
                action = activity.get("action")
                ts = activity.get("timestamp")
                if action == "open":
                    payload.events.append(
                        EventRecord(
                            source_campaign_id=campaign_id,
                            recipient_email=email,
                            event_type="open",
                            event_timestamp=ts,
                            ip_address=activity.get("ip"),
                        )
                    )
                elif action == "click":
                    payload.events.append(
                        EventRecord(
                            source_campaign_id=campaign_id,
                            recipient_email=email,
                            event_type="click",
                            event_timestamp=ts,
                            ip_address=activity.get("ip"),
                            link_url=activity.get("url"),
                        )
                    )

        all_ts = [e.event_timestamp for e in payload.events] + [
            s.delivered_at for s in payload.sends if s.delivered_at
        ]
        if all_ts:
            payload.period_start = min(all_ts)
            payload.period_end = max(all_ts)

        return payload


def _load_mock(filename: str) -> list[dict]:
    path = CONNECTOR_DIR / "mock" / filename
    return json.loads(path.read_text(encoding="utf-8"))
