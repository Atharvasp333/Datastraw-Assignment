"""Order storage for OrderDesk: Neon Postgres for real calls, an in-memory copy for tests and evals.

Plain Python, no LiveKit. The Postgres store uses the blocking psycopg driver inside a worker
thread (asyncio.to_thread), so a slow query never stalls the audio. psycopg's async mode is
not used because it cannot run on the Windows event loop LiveKit uses.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, TypeVar

import psycopg
from psycopg.rows import dict_row

from .order_desk import Order
from .seed_data import build_orders

T = TypeVar("T")

ORDER_COLUMNS = (
    "order_id, customer_name, phone_last4, item, value_inr, payment_method, status, carrier, "
    "tracking_id, ordered_at, expected_delivery_at, delivered_at, cancelled_at, notes"
)

SQL_GET_ORDER = f"SELECT {ORDER_COLUMNS} FROM orders WHERE order_id = %s"

# One statement, so two cancels or a cancel racing a status change cannot both win.
SQL_CANCEL_IF_PROCESSING = (
    "UPDATE orders SET status = 'Cancelled', cancelled_at = now(), updated_at = now() "
    "WHERE order_id = %s AND status = 'Processing'"
)

SQL_CREATE_CALL = "INSERT INTO calls (handed_off_to_human) VALUES (TRUE) RETURNING call_id"
SQL_MARK_CALL_HANDED_OFF = "UPDATE calls SET handed_off_to_human = TRUE WHERE call_id = %s"
SQL_SAVE_HANDOFF = (
    "INSERT INTO handoffs (call_id, customer_name, order_id, customer_verified, reason, summary) "
    "VALUES (%s, %s, %s, %s, %s, %s)"
)


class PostgresOrderStore:
    """Keeps one connection and reopens it if Neon has closed it."""

    def __init__(self, database_url: str, *, connect_timeout: int = 5) -> None:
        self._url = database_url
        self._connect_timeout = connect_timeout
        self._conn: psycopg.Connection | None = None
        self._lock = threading.Lock()

    async def get_order(self, order_id: str) -> Order | None:
        def work(conn: psycopg.Connection) -> Order | None:
            row = conn.execute(SQL_GET_ORDER, (order_id,)).fetchone()
            return Order.from_row(row) if row else None

        return await self._in_thread(work)

    async def cancel_if_processing(self, order_id: str) -> bool:
        def work(conn: psycopg.Connection) -> bool:
            return conn.execute(SQL_CANCEL_IF_PROCESSING, (order_id,)).rowcount == 1

        return await self._in_thread(work)

    async def save_handoff(
        self,
        *,
        call_id: str | None,
        order_id: str | None,
        customer_name: str | None,
        customer_verified: bool,
        reason: str,
        summary: str,
    ) -> str:
        def work(conn: psycopg.Connection) -> str:
            if call_id is None:
                row = conn.execute(SQL_CREATE_CALL).fetchone()
                new_call_id = row["call_id"]
            else:
                conn.execute(SQL_MARK_CALL_HANDED_OFF, (call_id,))
                new_call_id = call_id
            conn.execute(
                SQL_SAVE_HANDOFF,
                (new_call_id, customer_name, order_id, customer_verified, reason, summary),
            )
            return new_call_id

        return await self._in_thread(work)

    async def _in_thread(self, work: Callable[[psycopg.Connection], T]) -> T:
        return await asyncio.to_thread(self._run, work)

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


class InMemoryOrderStore:
    """The six demo orders in a dict. Same rules as the database, with no network."""

    def __init__(self, now: datetime | None = None) -> None:
        moment = now or datetime.now(timezone.utc)
        self.orders: dict[str, Order] = {row["order_id"]: Order.from_row(row) for row in build_orders(moment)}
        self.handoffs: list[dict[str, Any]] = []
        self.calls: list[str] = []
        self.fail = False  # set True to simulate a database outage
        self.delay = 0.0  # seconds, to simulate a slow database

    async def _gate(self) -> None:
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.fail:
            raise ConnectionError("simulated outage")

    async def get_order(self, order_id: str) -> Order | None:
        await self._gate()
        return self.orders.get(order_id)

    async def cancel_if_processing(self, order_id: str) -> bool:
        await self._gate()
        order = self.orders.get(order_id)
        if order is None or order.status != "Processing":
            return False
        self.orders[order_id] = replace(order, status="Cancelled", cancelled_at=datetime.now(timezone.utc))
        return True

    async def save_handoff(
        self,
        *,
        call_id: str | None,
        order_id: str | None,
        customer_name: str | None,
        customer_verified: bool,
        reason: str,
        summary: str,
    ) -> str:
        await self._gate()
        if call_id is None:
            call_id = f"CALL-{len(self.calls) + 1:04d}"
            self.calls.append(call_id)
        self.handoffs.append(
            {
                "call_id": call_id,
                "order_id": order_id,
                "customer_name": customer_name,
                "customer_verified": customer_verified,
                "reason": reason,
                "summary": summary,
            }
        )
        return call_id
