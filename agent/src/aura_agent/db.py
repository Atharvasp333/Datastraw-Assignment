"""Neon Postgres access: connect, create the schema, and restore the demo orders."""

from __future__ import annotations

from importlib import resources

import psycopg
from psycopg.rows import dict_row

from .config import require


def connect(database_url: str | None = None) -> psycopg.Connection:
    """Open a connection. Rows come back as dicts. Falls back to DATABASE_URL."""
    url = database_url or require(["DATABASE_URL"])["DATABASE_URL"]
    return psycopg.connect(url, row_factory=dict_row, connect_timeout=15)


def apply_schema(conn: psycopg.Connection) -> None:
    """Create any missing tables and (re)create the reset_demo_orders() function. Existing data is left alone."""
    sql = resources.files("aura_agent").joinpath("schema.sql").read_text(encoding="utf-8")
    with conn.cursor() as cur:
        cur.execute(sql)
    conn.commit()


def reset_orders(conn: psycopg.Connection) -> int:
    """Insert or restore the six demo orders by calling the SQL function reset_demo_orders().

    The orders are defined once, in schema.sql, and the web app's "Reset demo data" button calls the same
    function. Calls, handoffs and settings are not touched. Returns the number of orders written.
    """
    with conn.cursor() as cur:
        cur.execute("SELECT reset_demo_orders() AS loaded")
        loaded = cur.fetchone()["loaded"]
    conn.commit()
    return loaded
