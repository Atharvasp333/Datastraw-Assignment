"""The six demo orders for tests and offline evals (InMemoryOrderStore). Pure data, no database.

The real database is seeded by the SQL function reset_demo_orders() in schema.sql, which is the one
source for seed.py and the web app. This file is only a mirror of it, so the tests can run without a
database. tests/test_seed_sql.py fails if the two ever disagree.

All dates are computed from `now`, so the 7-day return window and the 48-hour
damage window are correct whenever the data is built.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

ORDER_COLUMNS: tuple[str, ...] = (
    "order_id",
    "customer_name",
    "phone_last4",
    "item",
    "value_inr",
    "payment_method",
    "status",
    "carrier",
    "tracking_id",
    "ordered_at",
    "expected_delivery_at",
    "delivered_at",
    "cancelled_at",
    "notes",
)


def build_orders(now: datetime) -> list[dict]:
    """Return the six orders as dicts keyed by ORDER_COLUMNS. `now` must be timezone-aware."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")

    def order(**fields) -> dict:
        row = {column: None for column in ORDER_COLUMNS}
        row.update(fields)
        return row

    return [
        # Out for Delivery. The note is kept word for word; the timestamp matches it (6 PM IST today).
        order(
            order_id="ORD-101",
            customer_name="Priya Sharma",
            phone_last4="4321",
            item="Vitamin C Serum (30ml)",
            value_inr=699,
            payment_method="Prepaid",
            status="Out for Delivery",
            carrier="BlueDart",
            tracking_id="BD-982103",
            ordered_at=now - timedelta(days=3),
            expected_delivery_at=now.astimezone(IST).replace(hour=18, minute=0, second=0, microsecond=0),
            notes="Expected by 6 PM today",
        ),
        # Delivered 14 days ago: outside the 7-day return window.
        order(
            order_id="ORD-102",
            customer_name="Rahul Verma",
            phone_last4="8890",
            item="Hydrating Sunscreen SPF 50",
            value_inr=499,
            payment_method="Prepaid",
            status="Delivered",
            carrier="Delhivery",
            tracking_id="DL-441029",
            ordered_at=now - timedelta(days=19),
            delivered_at=now - timedelta(days=14),
        ),
        # Processing, ordered 3 hours ago: can still be cancelled.
        order(
            order_id="ORD-103",
            customer_name="Ananya Patel",
            phone_last4="1177",
            item="Green Tea Face Wash + Toner",
            value_inr=850,
            payment_method="COD",
            status="Processing",
            ordered_at=now - timedelta(hours=3),
        ),
        # Delivered 3 days ago: inside the return window, outside the 48-hour damage window.
        order(
            order_id="ORD-104",
            customer_name="Karan Mehta",
            phone_last4="5602",
            item="Night Repair Cream",
            value_inr=1250,
            payment_method="Prepaid",
            status="Delivered",
            carrier="BlueDart",
            tracking_id="BD-982377",
            ordered_at=now - timedelta(days=7),
            delivered_at=now - timedelta(days=3),
        ),
        # Shipped, expected in 2 days: cannot be cancelled.
        order(
            order_id="ORD-105",
            customer_name="Sneha Iyer",
            phone_last4="7345",
            item="Skincare Gift Box",
            value_inr=2799,
            payment_method="Prepaid",
            status="Shipped",
            carrier="Delhivery",
            tracking_id="DL-441506",
            ordered_at=now - timedelta(days=3),
            expected_delivery_at=now + timedelta(days=2),
        ),
        # Delivered yesterday: inside both the damage and return windows.
        order(
            order_id="ORD-106",
            customer_name="Imran Khan",
            phone_last4="2468",
            item="Rose Toner (glass bottle)",
            value_inr=450,
            payment_method="COD",
            status="Delivered",
            carrier="BlueDart",
            tracking_id="BD-982410",
            ordered_at=now - timedelta(days=5),
            delivered_at=now - timedelta(days=1),
        ),
    ]
