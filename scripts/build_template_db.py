"""Rebuild ``app/db/template.db`` from ``app/db/schema.sql``.

Run this whenever the schema changes. The resulting template.db is committed
to the repository so that end users get a pre-built database without needing
sqlite3 or Python to run schema migrations at startup — ``start.bat`` / ``start.sh``
just copies it into ``data/working.db`` on first run.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "app" / "db" / "schema.sql"
TEMPLATE_DB_PATH = REPO_ROOT / "app" / "db" / "template.db"


def build() -> None:
    if TEMPLATE_DB_PATH.exists():
        TEMPLATE_DB_PATH.unlink()

    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")

    conn = sqlite3.connect(TEMPLATE_DB_PATH)
    try:
        conn.executescript(schema_sql)
        conn.commit()
    finally:
        conn.close()

    size_kb = TEMPLATE_DB_PATH.stat().st_size / 1024
    print(f"Wrote {TEMPLATE_DB_PATH.relative_to(REPO_ROOT)} ({size_kb:.1f} KB)")


if __name__ == "__main__":
    build()
