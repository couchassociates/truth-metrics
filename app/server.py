"""Flask application for the Email Engagement Analyzer.

Routes:
    GET  /                               — dashboard / list of batches
    GET  /batches/<id>                   — batch detail (campaign breakdown)
    GET  /connections                    — list connections (credentials)
    POST /connections                    — create a connection
    POST /connections/<id>/delete        — delete a connection
    POST /connections/<id>/pull          — trigger a data pull for a connection

The dashboard is server-rendered Jinja2 with a single stylesheet; no JS build step.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

import logging
import traceback
from logging import FileHandler, StreamHandler
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, url_for

from .database import close_connection, execute, get_connection, query, query_one
from .distribution import (
    closest_tau_index,
    compute_histogram,
    find_inflection_point,
    format_duration,
    get_event_deltas,
    truth_curve,
    TAU_VALUES_SECONDS,
)
from .metrics import batch_summary, campaign_summary, format_rate


# ---------------------------------------------------------------------------
# Logging — dual handler (console + file). Each ``start.bat`` / ``start.sh``
# invocation opens the log file in ``'w'`` mode so the file always contains
# only the current session, which makes sharing it for debugging trivial.
# ---------------------------------------------------------------------------
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / "server.log"

_root_logger = logging.getLogger()
_already_configured = any(
    isinstance(h, FileHandler) and getattr(h, "baseFilename", "") == str(LOG_FILE)
    for h in _root_logger.handlers
)
if not _already_configured:
    _formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s — %(message)s")

    _console_handler = StreamHandler()
    _console_handler.setFormatter(_formatter)

    _file_handler = FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    _file_handler.setFormatter(_formatter)

    # Wipe any pre-existing handlers so we don't double-log.
    for _h in list(_root_logger.handlers):
        _root_logger.removeHandler(_h)

    _root_logger.setLevel(logging.INFO)
    _root_logger.addHandler(_console_handler)
    _root_logger.addHandler(_file_handler)

    logging.info("=" * 70)
    logging.info("Email Engagement Analyzer session starting. Log file: %s", LOG_FILE)
    logging.info("=" * 70)

# Connector registry is imported lazily inside handlers to keep the app
# import-safe even while connectors are being developed.


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder="dashboard/templates",
        static_folder="dashboard/static",
    )
    app.teardown_appcontext(close_connection)
    app.jinja_env.filters["rate"] = format_rate
    app.jinja_env.filters["duration"] = format_duration

    # --- Dashboard routes -----------------------------------------------------

    @app.route("/")
    def index():
        batches = query(
            """
            SELECT b.*, c.display_name AS connection_name
              FROM batches b
              LEFT JOIN connections c ON c.id = b.connection_id
             ORDER BY b.ingested_at DESC
            """
        )
        conn = get_connection()
        summaries = {b["id"]: batch_summary(conn, b["id"]).as_dict() for b in batches}
        return render_template("index.html", batches=batches, summaries=summaries)

    @app.route("/batches/<int:batch_id>/distribution")
    def batch_distribution(batch_id: int):
        batch = query_one("SELECT * FROM batches WHERE id = ?", (batch_id,))
        if batch is None:
            abort(404)

        conn = get_connection()
        deltas = get_event_deltas(conn, batch_id)
        summary = batch_summary(conn, batch_id)
        sends = summary.sends

        open_curve = truth_curve(deltas, sends, "open")
        click_curve = truth_curve(deltas, sends, "click")
        open_histogram = compute_histogram(deltas, "open")
        click_histogram = compute_histogram(deltas, "click")
        open_inflection = find_inflection_point(deltas, "open", default=60.0)
        click_inflection = find_inflection_point(deltas, "click", default=5.0)
        default_tau_index = closest_tau_index(open_inflection)

        return render_template(
            "batch_distribution.html",
            batch=batch,
            sends=sends,
            reported_summary=summary.as_dict(),
            open_curve=open_curve,
            click_curve=click_curve,
            open_histogram=open_histogram,
            click_histogram=click_histogram,
            open_inflection=open_inflection,
            click_inflection=click_inflection,
            tau_values=TAU_VALUES_SECONDS,
            default_tau_index=default_tau_index,
        )

    @app.route("/batches/<int:batch_id>")
    def batch_detail(batch_id: int):
        batch = query_one("SELECT * FROM batches WHERE id = ?", (batch_id,))
        if batch is None:
            abort(404)

        campaigns = query(
            """
            SELECT *
              FROM campaigns
             WHERE batch_id = ?
             ORDER BY send_timestamp DESC, name
            """,
            (batch_id,),
        )

        conn = get_connection()
        campaign_rows = []
        for c in campaigns:
            summary = campaign_summary(conn, batch_id, c["source_campaign_id"])
            campaign_rows.append({"campaign": c, "summary": summary.as_dict()})

        batch_total = batch_summary(conn, batch_id).as_dict()

        return render_template(
            "batch_detail.html",
            batch=batch,
            campaign_rows=campaign_rows,
            batch_total=batch_total,
        )

    # --- Connections ----------------------------------------------------------

    @app.route("/connections")
    def connections_list():
        conns = query(
            """
            SELECT id, source_system, display_name, use_mock, created_at, last_used_at
              FROM connections
             ORDER BY source_system, display_name
            """
        )
        from connectors import list_available_connectors  # noqa: WPS433 (runtime import)
        available = list_available_connectors()
        return render_template("connections.html", connections=conns, available=available)

    @app.route("/connections", methods=["POST"])
    def connections_create():
        source_system = request.form.get("source_system", "").strip()
        display_name = request.form.get("display_name", "").strip()
        use_mock = 1 if request.form.get("use_mock") == "on" else 0

        if not source_system or not display_name:
            abort(400, "source_system and display_name are required")

        from connectors import get_connector_class  # noqa: WPS433
        connector_class = get_connector_class(source_system)
        if connector_class is None:
            abort(400, f"unknown source_system: {source_system}")

        # Collect declared credential fields from the connector's schema.
        creds = {}
        for field in connector_class.CREDENTIAL_FIELDS:
            value = request.form.get(f"cred__{field.name}", "")
            creds[field.name] = value

        execute(
            """
            INSERT INTO connections
                (source_system, display_name, credentials_json, use_mock, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                source_system,
                display_name,
                json.dumps(creds),
                use_mock,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        return redirect(url_for("connections_list"))

    @app.route("/connections/<int:connection_id>/delete", methods=["POST"])
    def connections_delete(connection_id: int):
        execute("DELETE FROM connections WHERE id = ?", (connection_id,))
        return redirect(url_for("connections_list"))

    @app.route("/connections/<int:connection_id>/pull", methods=["POST"])
    def connections_pull(connection_id: int):
        from connectors import get_connector_class  # noqa: WPS433
        from connectors._base.base import (  # noqa: WPS433
            ConnectorConfigError,
            ConnectorRuntimeError,
        )

        conn_row = query_one(
            "SELECT * FROM connections WHERE id = ?", (connection_id,)
        )
        if conn_row is None:
            abort(404)

        connector_class = get_connector_class(conn_row["source_system"])
        if connector_class is None:
            return render_template(
                "pull_error.html",
                connection=conn_row,
                error_kind="Connector not registered",
                error_message=(
                    f"No connector is registered for source system "
                    f"'{conn_row['source_system']}'. This usually means the "
                    f"connector code was removed but the connection row remains."
                ),
                detail=None,
            ), 500

        credentials = json.loads(conn_row["credentials_json"] or "{}")
        connector = connector_class(
            credentials=credentials,
            use_mock=bool(conn_row["use_mock"]),
        )

        db_conn = get_connection()
        try:
            batch_id = connector.ingest(db_conn, connection_id=connection_id)
        except ConnectorConfigError as err:
            app.logger.warning("Pull failed (config): %s", err)
            return render_template(
                "pull_error.html",
                connection=conn_row,
                error_kind="Configuration error",
                error_message=str(err),
                detail="Edit this connection's credentials and try again.",
            ), 400
        except ConnectorRuntimeError as err:
            app.logger.warning("Pull failed (runtime): %s", err)
            return render_template(
                "pull_error.html",
                connection=conn_row,
                error_kind="Upstream API error",
                error_message=str(err),
                detail="The ESP rejected the request or did not respond as expected. Check the server log for details.",
            ), 502
        except NotImplementedError as err:
            app.logger.info("Pull blocked (not implemented): %s", err)
            return render_template(
                "pull_error.html",
                connection=conn_row,
                error_kind="Live mode not implemented",
                error_message=str(err),
                detail=(
                    "Edit this connection and check 'Use mock data' to preview "
                    "the dashboard with sample fixtures while live mode is in development."
                ),
            ), 501
        except Exception as err:  # noqa: BLE001
            app.logger.error("Pull failed (unexpected): %s\n%s", err, traceback.format_exc())
            return render_template(
                "pull_error.html",
                connection=conn_row,
                error_kind="Unexpected error",
                error_message=f"{type(err).__name__}: {err}",
                detail="Check the server log for the full stack trace.",
            ), 500

        execute(
            "UPDATE connections SET last_used_at = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(), connection_id),
        )
        return redirect(url_for("batch_detail", batch_id=batch_id))

    # --- New-connection form (pre-populated with connector's credential schema)

    @app.route("/connections/new/<source_system>")
    def connections_new(source_system: str):
        from connectors import get_connector_class  # noqa: WPS433
        connector_class = get_connector_class(source_system)
        if connector_class is None:
            abort(404)
        return render_template(
            "connection_new.html",
            source_system=source_system,
            fields=connector_class.CREDENTIAL_FIELDS,
            connector_label=connector_class.LABEL,
        )

    return app


# Flask's ``flask run`` loader looks for ``app`` in ``app.server``.
app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5858, debug=True)
