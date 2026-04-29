"""End-to-end test: run a connector's mock fetch through ingest() and verify the DB state."""
from __future__ import annotations

from app.metrics import batch_summary
from connectors.eloqua.connector import EloquaConnector


def test_eloqua_mock_ingest_populates_all_tables(in_memory_db):
    conn = in_memory_db
    connector = EloquaConnector(credentials={}, use_mock=True)
    batch_id = connector.ingest(conn, connection_id=None)

    batch_row = conn.execute(
        "SELECT * FROM batches WHERE id = ?", (batch_id,)
    ).fetchone()
    assert batch_row is not None
    assert batch_row["source_system"] == "eloqua"
    assert batch_row["record_count"] > 0

    campaigns = conn.execute(
        "SELECT COUNT(*) FROM campaigns WHERE batch_id = ?", (batch_id,)
    ).fetchone()[0]
    assert campaigns >= 3

    sends = conn.execute(
        "SELECT COUNT(*) FROM sends WHERE batch_id = ?", (batch_id,)
    ).fetchone()[0]
    assert sends > 0

    events = conn.execute(
        "SELECT COUNT(*) FROM events WHERE batch_id = ?", (batch_id,)
    ).fetchone()[0]
    assert events > 0


def test_eloqua_mock_recipient_hashes_are_sha256_hex(in_memory_db):
    conn = in_memory_db
    connector = EloquaConnector(credentials={}, use_mock=True)
    batch_id = connector.ingest(conn, connection_id=None)

    hashes = [
        row["recipient_hash"]
        for row in conn.execute(
            "SELECT recipient_hash FROM sends WHERE batch_id = ?", (batch_id,)
        ).fetchall()
    ]
    assert hashes
    for h in hashes:
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)


def test_eloqua_mock_batch_summary_nonzero(in_memory_db):
    conn = in_memory_db
    connector = EloquaConnector(credentials={}, use_mock=True)
    batch_id = connector.ingest(conn, connection_id=None)

    summary = batch_summary(conn, batch_id)
    assert summary.sends > 0
    assert summary.unique_opens > 0
    assert summary.unique_clicks > 0
    assert summary.open_rate is not None
    assert summary.click_through_rate is not None
    assert summary.click_to_open_rate is not None
