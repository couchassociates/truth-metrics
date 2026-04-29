"""Eloqua connector — live + mock modes.

Oracle Eloqua exposes a REST API under an account-specific base URL discovered
via the ``login.eloqua.com/id`` endpoint. Authentication is HTTP Basic with
the username ``"<site_name>\\<username>"`` and the user's password.

Activity data is pulled via the **Bulk API** (``/API/Bulk/2.0/...``), not the
synchronous REST API, because activity volumes can be large. The Bulk API
flow is asynchronous:

    1. POST an export definition for one activity type (e.g. EmailOpen).
    2. POST a sync that references the export.
    3. Poll the sync until it returns ``status = 'success'``.
    4. GET the synced data, paginated by ``offset`` and ``limit``.

This connector runs three exports — ``EmailSend``, ``EmailOpen``,
``EmailClickthrough`` — combines the results, derives the campaign list from
unique ``Asset.Id`` values across activities, and returns a canonical
:class:`BatchPayload`.

Docs:

- API overview ........... https://docs.oracle.com/en/cloud/saas/marketing/eloqua-rest-api/
- Bulk API activities ... https://docs.oracle.com/en/cloud/saas/marketing/eloqua-rest-api/op-api-bulk-2.0-activities-exports-post.html
- Activity field reference https://docs.oracle.com/en/cloud/saas/marketing/eloqua-develop/Developers/BulkAPI/Reference/activity-fields.htm
"""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

from .._base.base import (
    BaseConnector,
    BatchPayload,
    CampaignRecord,
    ConnectorConfigError,
    ConnectorRuntimeError,
    CredentialField,
    EventRecord,
    SendRecord,
)


log = logging.getLogger("connectors.eloqua")
CONNECTOR_DIR = Path(__file__).resolve().parent

# Bulk API tunables
BULK_API_PREFIX = "/API/Bulk/2.0"
SYNC_POLL_INTERVAL_SECONDS = 2.0
SYNC_POLL_TIMEOUT_SECONDS = 600  # 10 minutes
DATA_PAGE_LIMIT = 1000  # Bulk API hard max is 50000; 1000 keeps responses small.
HTTP_TIMEOUT_SECONDS = 60.0


def _bulk_path(uri: str) -> str:
    """Convert a Bulk-API-relative URI to a full path on the Bulk API.

    Eloqua's Bulk API returns ``uri`` fields like ``/syncs/123`` or
    ``/activities/exports/456`` that are relative to ``/API/Bulk/2.0``.
    Hitting them directly (``{base}/syncs/123``) lands on the front-end's
    catch-all and returns 200 with an empty body, which is impossible to
    debug after the fact. This helper makes sure we always prepend the
    Bulk API root before issuing follow-up requests.
    """
    if uri.startswith(BULK_API_PREFIX):
        return uri
    if not uri.startswith("/"):
        uri = "/" + uri
    return f"{BULK_API_PREFIX}{uri}"


def _safe_json(resp, what: str) -> dict[str, Any]:
    """``resp.json()`` with a useful error if the response body isn't JSON.

    The Bulk API normally returns valid JSON for both success and error
    responses, but front-end load balancers, proxy errors, and wrong-path
    requests can return HTML or empty bodies. Bubbling up
    :class:`json.JSONDecodeError` directly is opaque; this helper turns it
    into a connector error that names the operation and shows the body.
    """
    try:
        return resp.json()
    except json.JSONDecodeError as err:
        body = (resp.text or "").strip() or "<empty body>"
        raise ConnectorRuntimeError(
            f"Eloqua {what} returned non-JSON response (HTTP {resp.status_code}): "
            f"{body[:300]}"
        ) from err


class EloquaConnector(BaseConnector):
    SOURCE_SYSTEM = "eloqua"
    LABEL = "Oracle Eloqua"

    CREDENTIAL_FIELDS = [
        CredentialField(
            name="site_name",
            label="Site name (company)",
            placeholder="AcmeCorp",
            help_text="The Eloqua 'Company' name you use to log in — case-sensitive.",
        ),
        CredentialField(
            name="username",
            label="Username",
            placeholder="username",
        ),
        CredentialField(
            name="password",
            label="Password",
            input_type="password",
        ),
        CredentialField(
            name="lookback_days",
            label="Lookback window (days)",
            placeholder="30",
            required=False,
            help_text="How far back to pull activity. Defaults to 30 if left blank.",
        ),
    ]

    # ------------------------------------------------------------------
    # Top-level entry point
    # ------------------------------------------------------------------

    def fetch_batch(self) -> BatchPayload:
        if self.use_mock:
            return self._fetch_mock()
        return self._fetch_live()

    # ------------------------------------------------------------------
    # Live mode
    # ------------------------------------------------------------------

    def _fetch_live(self) -> BatchPayload:
        site, user, pwd, lookback_days = self._validated_credentials()

        log.info("Eloqua: discovering base URL for site=%s", site)
        base_url = self._discover_base_url(site, user, pwd)
        log.info("Eloqua: base URL = %s", base_url)

        session = requests.Session()
        session.auth = (f"{site}\\{user}", pwd)

        since_dt = datetime.now(timezone.utc) - timedelta(days=lookback_days)
        # Eloqua Bulk filter language uses 'yyyy-MM-dd HH:mm:ss.SSS' with literal dots/spaces.
        since_str = since_dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        log.info("Eloqua: pulling activities since %s UTC (lookback %d days)", since_str, lookback_days)

        sends = self._export_activity(session, base_url, "EmailSend", since_str)
        opens = self._export_activity(session, base_url, "EmailOpen", since_str)
        clicks = self._export_activity(session, base_url, "EmailClickthrough", since_str)

        log.info(
            "Eloqua: ingested %d sends, %d opens, %d clicks",
            len(sends),
            len(opens),
            len(clicks),
        )

        payload = self._assemble_payload(sends, opens, clicks, lookback_days)
        return payload

    # ------------------------------------------------------------------
    # Credentials handling
    # ------------------------------------------------------------------

    def _validated_credentials(self) -> tuple[str, str, str, int]:
        creds = self.credentials or {}
        site = (creds.get("site_name") or "").strip()
        user = (creds.get("username") or "").strip()
        pwd = creds.get("password") or ""

        missing = [
            name for name, value in
            [("site_name", site), ("username", user), ("password", pwd)]
            if not value
        ]
        if missing:
            raise ConnectorConfigError(
                f"Eloqua connection is missing required field(s): {', '.join(missing)}. "
                "Edit the connection and supply site name, username, and password."
            )

        lookback_str = (creds.get("lookback_days") or "30").strip() or "30"
        try:
            lookback_days = int(lookback_str)
        except ValueError:
            raise ConnectorConfigError(
                f"Lookback (days) must be a whole number. Got {lookback_str!r}."
            )
        if lookback_days <= 0 or lookback_days > 3650:
            raise ConnectorConfigError(
                f"Lookback (days) must be between 1 and 3650. Got {lookback_days}."
            )

        return site, user, pwd, lookback_days

    # ------------------------------------------------------------------
    # Eloqua API helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _discover_base_url(site: str, user: str, pwd: str) -> str:
        """Resolve the per-account Eloqua API base URL via login.eloqua.com/id."""
        try:
            resp = requests.get(
                "https://login.eloqua.com/id",
                auth=(f"{site}\\{user}", pwd),
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        except requests.RequestException as err:
            raise ConnectorRuntimeError(
                f"Could not reach login.eloqua.com: {err}"
            ) from err

        if resp.status_code == 401:
            raise ConnectorConfigError(
                "Eloqua rejected the credentials (401). Check site name, username, and password."
            )
        if resp.status_code != 200:
            raise ConnectorRuntimeError(
                f"Eloqua login returned HTTP {resp.status_code}: {resp.text[:200]}"
            )

        # When credentials are wrong, login.eloqua.com sometimes returns 200 with empty body.
        body_text = resp.text.strip()
        if not body_text:
            raise ConnectorConfigError(
                "Eloqua login returned an empty response — usually means credentials are wrong "
                "even though the API responded with 200. Check site name and password."
            )

        try:
            data = resp.json()
        except json.JSONDecodeError as err:
            raise ConnectorRuntimeError(
                f"Eloqua login response was not JSON: {body_text[:200]}"
            ) from err

        base = (data.get("urls") or {}).get("base")
        if not base:
            raise ConnectorRuntimeError(
                f"Eloqua login response did not include a base URL: {data!r}"
            )
        return base.rstrip("/")

    def _export_activity(
        self,
        session: requests.Session,
        base_url: str,
        activity_type: str,
        since_str: str,
    ) -> list[dict[str, Any]]:
        """Run one full Bulk-API export for a single activity type."""
        log.info("Eloqua: creating %s export", activity_type)
        export_uri = self._create_export(session, base_url, activity_type, since_str)

        log.info("Eloqua: triggering sync for %s (export=%s)", activity_type, export_uri)
        sync_uri = self._trigger_sync(session, base_url, export_uri)

        log.info("Eloqua: polling %s sync %s", activity_type, sync_uri)
        self._poll_sync(session, base_url, sync_uri, activity_type)

        log.info("Eloqua: reading %s data from %s", activity_type, sync_uri)
        rows = self._read_data(session, base_url, sync_uri)

        # Best-effort cleanup. Failure here is not fatal — Eloqua expires
        # exports automatically after a few weeks.
        try:
            session.delete(
                f"{base_url}{_bulk_path(export_uri)}",
                timeout=HTTP_TIMEOUT_SECONDS,
            )
        except requests.RequestException as err:
            log.warning("Eloqua: failed to delete export %s: %s", export_uri, err)

        return rows

    @staticmethod
    def _activity_export_definition(activity_type: str, since_str: str) -> dict[str, Any]:
        """Build a Bulk-API export definition for a single activity type.

        Eloqua validates the field set strictly per activity type. ``EmailSend``
        is dispatched server-side and has no recipient IP; ``IpAddress`` is only
        valid on ``EmailOpen`` and ``EmailClickthrough``. ``EmailWebLink`` is
        only valid on ``EmailClickthrough``. Including a field that isn't valid
        for the chosen type causes Eloqua to reject the export with HTTP 400
        and a list of valid fields in the response body.

        We keep the field set minimal — only what ``_assemble_payload`` actually
        consumes — to reduce future validation surface.
        """
        # Universal: valid for all three activity types we use.
        fields: dict[str, str] = {
            "ActivityDate": "{{Activity.CreatedAt}}",
            "EmailAddress": "{{Activity.Field(EmailAddress)}}",
            "AssetId": "{{Activity.Asset.Id}}",
            "AssetName": "{{Activity.Asset.Name}}",
            "CampaignId": "{{Activity.Campaign.Id}}",
        }
        # Recipient-interaction events have an IP. Send events don't.
        if activity_type in ("EmailOpen", "EmailClickthrough"):
            fields["IpAddress"] = "{{Activity.Field(IpAddress)}}"
        # Click-only: the URL the recipient clicked.
        if activity_type == "EmailClickthrough":
            fields["EmailWebLink"] = "{{Activity.Field(EmailWebLink)}}"

        return {
            "name": f"Email Engagement Analyzer — {activity_type}",
            "fields": fields,
            "filter": (
                f"'{{{{Activity.Type}}}}'='{activity_type}'"
                f" AND '{{{{Activity.CreatedAt}}}}'>='{since_str}'"
            ),
        }

    def _create_export(
        self,
        session: requests.Session,
        base_url: str,
        activity_type: str,
        since_str: str,
    ) -> str:
        body = self._activity_export_definition(activity_type, since_str)
        resp = session.post(
            f"{base_url}{BULK_API_PREFIX}/activities/exports",
            json=body,
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        if resp.status_code not in (200, 201):
            raise ConnectorRuntimeError(
                f"Eloqua export creation failed for {activity_type}: "
                f"HTTP {resp.status_code} — {resp.text[:300]}"
            )
        body_json = _safe_json(resp, f"export creation for {activity_type}")
        uri = body_json.get("uri")
        if not uri:
            raise ConnectorRuntimeError(
                f"Eloqua export response missing 'uri' field: {resp.text[:300]}"
            )
        return uri

    def _trigger_sync(
        self,
        session: requests.Session,
        base_url: str,
        export_uri: str,
    ) -> str:
        # ``syncedInstanceUri`` in the request body is the bulk-relative form
        # the API returned to us — Eloqua expects it as-is, NOT qualified with
        # /API/Bulk/2.0 — so don't run it through _bulk_path here.
        resp = session.post(
            f"{base_url}{BULK_API_PREFIX}/syncs",
            json={"syncedInstanceUri": export_uri},
            timeout=HTTP_TIMEOUT_SECONDS,
        )
        if resp.status_code not in (200, 201):
            raise ConnectorRuntimeError(
                f"Eloqua sync trigger failed: HTTP {resp.status_code} — {resp.text[:300]}"
            )
        body_json = _safe_json(resp, "sync trigger")
        uri = body_json.get("uri")
        if not uri:
            raise ConnectorRuntimeError(
                f"Eloqua sync response missing 'uri': {resp.text[:300]}"
            )
        return uri

    def _poll_sync(
        self,
        session: requests.Session,
        base_url: str,
        sync_uri: str,
        activity_type: str,
    ) -> None:
        deadline = time.monotonic() + SYNC_POLL_TIMEOUT_SECONDS
        full_path = _bulk_path(sync_uri)
        while time.monotonic() < deadline:
            resp = session.get(
                f"{base_url}{full_path}",
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            if resp.status_code != 200:
                raise ConnectorRuntimeError(
                    f"Eloqua sync poll failed: HTTP {resp.status_code} — {resp.text[:300]}"
                )
            body_json = _safe_json(resp, f"sync poll for {activity_type}")
            status = body_json.get("status")
            log.debug("Eloqua: %s sync status = %s", activity_type, status)
            if status == "success":
                return
            if status in ("error", "warning"):
                # Warning means the sync completed with issues — Eloqua still produces
                # data, so we treat it as recoverable and continue. Log loudly.
                if status == "warning":
                    log.warning("Eloqua: %s sync completed with warnings", activity_type)
                    return
                raise ConnectorRuntimeError(
                    f"Eloqua sync for {activity_type} returned status='{status}'."
                )
            time.sleep(SYNC_POLL_INTERVAL_SECONDS)

        raise ConnectorRuntimeError(
            f"Eloqua sync for {activity_type} did not complete within "
            f"{SYNC_POLL_TIMEOUT_SECONDS} seconds."
        )

    def _read_data(
        self,
        session: requests.Session,
        base_url: str,
        sync_uri: str,
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        offset = 0
        full_path = _bulk_path(sync_uri)
        while True:
            resp = session.get(
                f"{base_url}{full_path}/data",
                params={"limit": DATA_PAGE_LIMIT, "offset": offset},
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            if resp.status_code != 200:
                raise ConnectorRuntimeError(
                    f"Eloqua sync data read failed at offset {offset}: "
                    f"HTTP {resp.status_code} — {resp.text[:300]}"
                )
            page = _safe_json(resp, f"sync data read at offset {offset}")
            items = page.get("items", []) or []
            rows.extend(items)
            log.debug(
                "Eloqua: read page offset=%d items=%d hasMore=%s",
                offset, len(items), page.get("hasMore"),
            )
            if not page.get("hasMore"):
                break
            offset += DATA_PAGE_LIMIT
        return rows

    # ------------------------------------------------------------------
    # Payload assembly
    # ------------------------------------------------------------------

    def _assemble_payload(
        self,
        sends: list[dict[str, Any]],
        opens: list[dict[str, Any]],
        clicks: list[dict[str, Any]],
        lookback_days: int,
    ) -> BatchPayload:
        payload = BatchPayload(notes=f"Live Eloqua pull, lookback {lookback_days} days.")
        campaigns_seen: dict[str, CampaignRecord] = {}

        def remember_campaign(row: dict[str, Any]) -> str:
            """Return the canonical source_campaign_id for a row, recording the
            campaign metadata if not already seen."""
            campaign_id = str(
                row.get("AssetId")
                or row.get("CampaignId")
                or ""
            )
            if not campaign_id:
                return ""
            if campaign_id not in campaigns_seen:
                campaigns_seen[campaign_id] = CampaignRecord(
                    source_campaign_id=campaign_id,
                    name=row.get("AssetName") or None,
                    subject_line=None,  # Not available from activity export.
                    send_timestamp=_normalize_timestamp(row.get("ActivityDate")),
                )
            return campaign_id

        for row in sends:
            cid = remember_campaign(row)
            if not cid:
                continue
            payload.sends.append(
                SendRecord(
                    source_campaign_id=cid,
                    recipient_email=row.get("EmailAddress") or "",
                    delivered_at=_normalize_timestamp(row.get("ActivityDate")),
                )
            )

        for row in opens:
            cid = remember_campaign(row)
            if not cid:
                continue
            ts = _normalize_timestamp(row.get("ActivityDate"))
            if ts is None:
                continue
            payload.events.append(
                EventRecord(
                    source_campaign_id=cid,
                    recipient_email=row.get("EmailAddress") or "",
                    event_type="open",
                    event_timestamp=ts,
                    ip_address=row.get("IpAddress") or None,
                )
            )

        for row in clicks:
            cid = remember_campaign(row)
            if not cid:
                continue
            ts = _normalize_timestamp(row.get("ActivityDate"))
            if ts is None:
                continue
            payload.events.append(
                EventRecord(
                    source_campaign_id=cid,
                    recipient_email=row.get("EmailAddress") or "",
                    event_type="click",
                    event_timestamp=ts,
                    ip_address=row.get("IpAddress") or None,
                    link_url=row.get("EmailWebLink") or None,
                )
            )

        payload.campaigns = list(campaigns_seen.values())

        all_ts = [e.event_timestamp for e in payload.events] + [
            s.delivered_at for s in payload.sends if s.delivered_at
        ]
        if all_ts:
            payload.period_start = min(all_ts)
            payload.period_end = max(all_ts)

        return payload

    # ------------------------------------------------------------------
    # Mock mode
    # ------------------------------------------------------------------

    def _fetch_mock(self) -> BatchPayload:
        campaigns = _load_mock("campaigns.json")
        activities = _load_mock("activities.json")

        payload = BatchPayload(notes="Mock data — sample Eloqua fixtures.")
        for c in campaigns:
            payload.campaigns.append(
                CampaignRecord(
                    source_campaign_id=str(c["id"]),
                    name=c.get("name"),
                    subject_line=c.get("subject"),
                    send_timestamp=c.get("sendAt"),
                )
            )

        for a in activities:
            activity_type = a.get("activityType", "")
            ts = a.get("activityDate")
            source_campaign_id = str(a.get("emailId") or a.get("campaignId") or "")
            email = a.get("emailAddress", "")

            if activity_type == "EmailSend":
                payload.sends.append(
                    SendRecord(
                        source_campaign_id=source_campaign_id,
                        recipient_email=email,
                        delivered_at=ts,
                    )
                )
            elif activity_type == "EmailOpen":
                payload.events.append(
                    EventRecord(
                        source_campaign_id=source_campaign_id,
                        recipient_email=email,
                        event_type="open",
                        event_timestamp=ts,
                        user_agent=a.get("userAgent"),
                        ip_address=a.get("ipAddress"),
                    )
                )
            elif activity_type == "EmailClickthrough":
                payload.events.append(
                    EventRecord(
                        source_campaign_id=source_campaign_id,
                        recipient_email=email,
                        event_type="click",
                        event_timestamp=ts,
                        user_agent=a.get("userAgent"),
                        ip_address=a.get("ipAddress"),
                        link_url=a.get("targetUrl"),
                    )
                )

        all_ts = [x.event_timestamp for x in payload.events] + [
            s.delivered_at for s in payload.sends if s.delivered_at
        ]
        if all_ts:
            payload.period_start = min(all_ts)
            payload.period_end = max(all_ts)

        return payload


def _normalize_timestamp(raw: str | None) -> str | None:
    """Coerce Eloqua's ``yyyy-MM-dd HH:mm:ss[.SSS]`` strings into ISO-8601 UTC.

    Eloqua bulk-export timestamps are reported as a space-separated UTC string,
    e.g. ``'2026-04-22 18:34:01.123'``. We replace the space with ``'T'`` and
    append ``'Z'`` to match the canonical schema's ISO-8601 expectation.

    Returns ``None`` if ``raw`` is empty.
    """
    if not raw:
        return None
    s = str(raw).strip()
    if not s:
        return None
    # If it already looks ISO-8601, return as-is.
    if "T" in s:
        return s if s.endswith("Z") or "+" in s[10:] else s + "Z"
    # Eloqua native form: 'yyyy-MM-dd HH:mm:ss[.SSS]'
    s = s.replace(" ", "T", 1)
    if not (s.endswith("Z") or "+" in s[10:] or "-" in s[11:]):
        s = s + "Z"
    return s


def _load_mock(filename: str) -> list[dict]:
    path = CONNECTOR_DIR / "mock" / filename
    return json.loads(path.read_text(encoding="utf-8"))
