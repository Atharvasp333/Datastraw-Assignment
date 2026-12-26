"""Neon Postgres access: connect, create the schema, and restore the demo orders."""

from __future__ import annotations

from datetime import datetime, timezone
from importlib import resources

import psycopg
from psycopg.rows import dict_row

from .config import require
from .seed_data import ORDER_COLUMNS, build_orders


def connect(database_url: str | None = None) -> psycopg.Connection:
    """Open a connection. Rows come back as dicts. Falls back to DATABASE_URL."""
    url = database_url or require(["DATABASE_URL"])["DATABASE_URL"]
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=15)


def apply_schema(conn: psycopg.Connection) -> None:
    """Create any missing tables. Existing data is left alone."""
    sql = resources.files("aura_agent").joinpath("schema.sql").read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


_UPSERT_ORDER = f"""
INSERT INTO orders ({", ".join(ORDER_COLUMNS)}, updated_at)
VALUES ({", ".join(f"%({c})s" for c in ORDER_COLUMNS)}, now())
ON CONFLICT (order_id) DO UPDATE SET
    {", ".join(f"{c} = EXCLUDED.{c}" for c in ORDER_COLUMNS if c != "order_id")},
    updated_at = now()
"""


def reset_orders(conn: psycopg.Connection, now: datetime | None = None) -> int:
    """Insert or restore the six demo orders, with times relative to `now`.

    Calls, handoffs and settings are not touched. Returns the number of orders written.
    """
    orders = build_orders(now or datetime.now(timezone.utc))
    with conn.cursor() as cur:
        for order in orders:
            cur.execute(_UPSERT_ORDER, order)
    conn.commit()
    return len(orders)
