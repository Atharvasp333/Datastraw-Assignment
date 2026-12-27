import asyncio
import time
from datetime import datetime, timezone

from aura_agent.order_desk import Order
from aura_agent.order_store import (
    SQL_CANCEL_IF_PROCESSING,
    SQL_CREATE_CALL,
    SQL_GET_ORDER,
    SQL_SAVE_HANDOFF,
    InMemoryOrderStore,
    PostgresOrderStore,
)

NOW = datetime(2026, 1, 15, 12, 0, tzinfo=timezone.utc)


def test_order_from_a_database_row_ignores_extra_columns():
    row = {
        "order_id": "ORD-1", "customer_name": "A", "phone_last4": "1234", "item": "x", "value_inr": 1,
        "payment_method": "COD", "status": "Processing", "ordered_at": NOW, "updated_at": NOW,
    }  # fmt: skip
    order = Order.from_row(row)
    assert order.order_id == "ORD-1" and order.delivered_at is None


def test_queries_use_parameters_not_string_building():
    for sql in (SQL_GET_ORDER, SQL_CANCEL_IF_PROCESSING, SQL_SAVE_HANDOFF):
        assert "%s" in sql
    assert "customer_verified" in SQL_SAVE_HANDOFF
    assert "RETURNING call_id" in SQL_CREATE_CALL


def test_handoffs_have_a_customer_verified_column_in_the_schema():
    from importlib import resources

    schema = resources.files("aura_agent").joinpath("schema.sql").read_text(encoding="utf-8")
    assert schema.count("customer_verified") >= 2  # in CREATE TABLE and in the ALTER for older databases


def test_the_database_runs_in_a_worker_thread_so_the_audio_loop_is_not_blocked():
    store = PostgresOrderStore("postgresql://unused")
    store._run = lambda work: time.sleep(0.3) or None  # a blocking driver call
    ticks = []

    async def scenario():
        async def ticker():
            while True:
                ticks.append(1)
                await asyncio.sleep(0.01)

        task = asyncio.create_task(ticker())
        await store.get_order("ORD-101")
        task.cancel()

    asyncio.run(scenario())
    assert len(ticks) >= 15


def test_in_memory_store_matches_the_seed_orders():
    store = InMemoryOrderStore(NOW)
    assert sorted(store.orders) == [f"ORD-{n}" for n in range(101, 107)]
    assert store.orders["ORD-103"].status == "Processing"