"""Where call records are written: Neon Postgres for real calls, a plain list for tests.
Same approach as order_store.py: the blocking psycopg driver in a worker thread, one connection of its own
(so saving a record never waits for an order query), reopened once if Neon has closed it.
The call_id comes from the database (CALL-0001, CALL-0002, ...). A call that was handed to a human already has a
row, made by the handoff; its record completes that row instead of adding a second one.
"""
from __future__ import annotations
import asyncio
import json
import threading
from collections.abc import Callable
from typing import Any, TypeVar
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
T = TypeVar("T")
# Both statements take their values from the same named fields, so a field cannot be missed in one of them.
FACT_COLUMNS = (
    "room_name, started_at, ended_at, order_id, customer_verified, tools_used, handed_off_to_human, "
    "voice_settings, transcript, customer_intent, customer_sentiment, language, resolution_status, call_summary, "
    "analysis_status"
)
SQL_INSERT_CALL = (
    f"INSERT INTO calls ({FACT_COLUMNS}) VALUES (%(room_name)s, %(started_at)s, %(ended_at)s, %(order_id)s, "
    "%(customer_verified)s, %(tools_used)s, %(handed_off_to_human)s, %(voice_settings)s, %(transcript)s, "
    "%(customer_intent)s, %(customer_sentiment)s, %(language)s, %(resolution_status)s, %(call_summary)s, "
    "%(analysis_status)s) RETURNING call_id"
)
SQL_COMPLETE_CALL = (
    "UPDATE calls SET room_name = %(room_name)s, started_at = %(started_at)s, ended_at = %(ended_at)s, "
    "order_id = %(order_id)s, customer_verified = %(customer_verified)s, tools_used = %(tools_used)s, "
    "handed_off_to_human = %(handed_off_to_human)s, voice_settings = %(voice_settings)s, "
    "transcript = %(transcript)s, customer_intent = %(customer_intent)s, customer_sentiment = %(customer_sentiment)s, "
    "language = %(language)s, resolution_status = %(resolution_status)s, call_summary = %(call_summary)s, "
    "analysis_status = %(analysis_status)s WHERE call_id = %(call_id)s RETURNING call_id"
)
SQL_SAVE_LABELS = (
    "UPDATE calls SET customer_intent = %s, customer_sentiment = %s, language = %s, resolution_status = %s, "
    "call_summary = %s, analysis_status = %s WHERE call_id = %s"
)
def _json(value: Any) -> Jsonb:
    return Jsonb(value, dumps=lambda obj: json.dumps(obj, ensure_ascii=False, default=str))
class PostgresCallStore:
    def __init__(self, database_url: str, *, connect_timeout: int = 5) -> None:
        self._url = database_url
        self._connect_timeout = connect_timeout
        self._conn: psycopg.Connection | None = None
        self._lock = threading.Lock()
    def warm(self) -> None:
        """Open the connection before the call starts, so saving at the end is one quick statement."""
        with self._lock:
            self._connection().execute("SELECT 1")
    async def save_facts(self, call_id: str | None, row: dict[str, Any]) -> str:
        values = {
            **row,
            "tools_used": _json(row["tools_used"]),
            "voice_settings": _json(row["voice_settings"]),
            "transcript": _json(row["transcript"]),
        }
        def work(conn: psycopg.Connection) -> str:
            if call_id is not None:
                updated = conn.execute(SQL_COMPLETE_CALL, {**values, "call_id": call_id}).fetchone()
                if updated:
                    return updated["call_id"]
            return conn.execute(SQL_INSERT_CALL, values).fetchone()["call_id"]
        return await asyncio.to_thread(self._run, work)
    async def save_labels(self, call_id: str, labels: dict[str, str], status: str) -> None:
        params = (
            labels["customer_intent"],
            labels["customer_sentiment"],
            labels["language"],
            labels["resolution_status"],
            labels["call_summary"],
            status,
            call_id,
        )
        await asyncio.to_thread(self._run, lambda conn: conn.execute(SQL_SAVE_LABELS, params))
    def _run(self, work: Callable[[psycopg.Connection], T]) -> T:
        with self._lock:
            for attempt in (1, 2):
                try:
                    conn = self._connection()
                    with conn.transaction():
                        return work(conn)
                except (psycopg.OperationalError, psycopg.InterfaceError):
                    self._close()  # Neon may have dropped an idle connection: reconnect once
                    if attempt == 2:
                        raise
            raise RuntimeError("unreachable")
    def _connection(self) -> psycopg.Connection:
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(
                self._url, row_factory=dict_row, connect_timeout=self._connect_timeout, autocommit=True
            )
        return self._conn
    def _close(self) -> None:
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
    def close(self) -> None:
        with self._lock:
            self._close()
class InMemoryCallStore:
    """Call rows in a dict, with the same two-step behaviour as the database."""
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.fail = False  # set True to simulate a database outage
        self.history: list[str] = []  # "facts" / "labels", to check the order of the two writes
    async def save_facts(self, call_id: str | None, row: dict[str, Any]) -> str:
        if self.fail:
            raise ConnectionError("simulated outage")
        self.history.append("facts")
        if call_id is None or call_id not in self.rows:
            call_id = call_id or f"CALL-{len(self.rows) + 1:04d}"
        self.rows[call_id] = {**self.rows.get(call_id, {}), **row, "call_id": call_id}
        return call_id
    async def save_labels(self, call_id: str, labels: dict[str, str], status: str) -> None:
        if self.fail:
            raise ConnectionError("simulated outage")
        self.history.append("labels")
        self.rows[call_id].update(labels, analysis_status=status)
    def by_room(self, room_name: str) -> dict[str, Any] | None:
        return next((row for row in self.rows.values() if row.get("room_name") == room_name), None)
