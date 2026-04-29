"""Marketo (Adobe) connector — mock-only in v1.

Marketo's REST API uses OAuth2 client-credentials (munchkin-id + client-id +
client-secret). Activity endpoints return paginated records keyed on ``activityTypeId``:

- ``6``  Send Email
- ``10`` Open Email
- ``11`` Click Email

Docs: https://developer.adobe.com/marketo-apis/api/

We don't have a live Marketo sandbox for v1; this connector is mock-only and
serves two purposes:

1. Confirm the canonical schema and BaseConnector interface generalize beyond Eloqua.
2. Let the dashboard demo a multi-source view.

When Marketo credentials become available, fill in ``_fetch_live()`` following
the pattern sketched in ``docs/connectors/marketo.md``.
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


class MarketoConnector(BaseConnector):
    SOURCE_SYSTEM = "marketo"
    LABEL = "Adobe Marketo"

    CREDENTIAL_FIELDS = [
        CredentialField(
            name="munchkin_id",
            label="Munchkin ID",
            placeholder="123-ABC-456",
        ),
        CredentialField(
            name="client_id",
            label="Client ID",
        ),
        CredentialField(
            name="client_secret",
            label="Client Secret",
            input_type="password",
        ),
        CredentialField(
            name="lookback_days",
            label="Lookback window (days)",
            placeholder="30",
            required=False,
        ),
    ]

    def fetch_batch(self) -> BatchPayload:
        if self.use_mock:
            return self._fetch_mock()
        raise NotImplementedError(
            "Live Marketo fetch is not yet implemented. Use mock mode. "
            "See docs/connectors/marketo.md for the planned API sequence."
        )

    def _fetch_mock(self) -> BatchPayload:
        data = _load_mock("activities.json")

        campaigns_by_id: dict[str, CampaignRecord] = {}
        payload = BatchPayload(notes="Mock data — sample Marketo fixtures.")

        for record in data:
            campaign_id = str(record.get("campaignId"))
            if campaign_id not in campaigns_by_id:
                campaigns_by_id[campaign_id] = CampaignRecord(
                    source_campaign_id=campaign_id,
                    name=record.get("campaignName"),
                    subject_line=record.get("subject"),
                    send_timestamp=record.get("campaignSendAt"),
                )

            activity_type_id = record.get("activityTypeId")
            ts = record.get("activityDate")
            email = record.get("leadEmail", "")

            if activity_type_id == 6:  # Send Email
                payload.sends.append(
                    SendRecord(
                        source_campaign_id=campaign_id,
                        recipient_email=email,
                        delivered_at=ts,
                    )
                )
            elif activity_type_id == 10:  # Open Email
                payload.events.append(
                    EventRecord(
                        source_campaign_id=campaign_id,
                        recipient_email=email,
                        event_type="open",
                        event_timestamp=ts,
                        user_agent=record.get("userAgent"),
                        ip_address=record.get("ipAddress"),
                    )
                )
            elif activity_type_id == 11:  # Click Email
                payload.events.append(
                    EventRecord(
                        source_campaign_id=campaign_id,
                        recipient_email=email,
                        event_type="click",
                        event_timestamp=ts,
                        user_agent=record.get("userAgent"),
                        ip_address=record.get("ipAddress"),
                        link_url=record.get("webpageUrl"),
                    )
                )

        payload.campaigns = list(campaigns_by_id.values())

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
