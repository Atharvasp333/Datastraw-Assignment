from datetime import datetime, timedelta, timezone

import pytest

from aura_agent.seed_data import IST, ORDER_COLUMNS, build_orders

NOW = datetime(2025, 6, 15, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def orders():
    return {o["order_id"]: o for o in build_orders(NOW)}


def test_six_orders_with_expected_ids(orders):
    assert list(orders) == [f"ORD-{n}" for n in range(101, 107)]


def test_every_order_has_exactly_the_schema_columns():
    for order in build_orders(NOW):
        assert set(order) == set(ORDER_COLUMNS)


def test_customers_phones_and_status(orders):
    expected = {
        "ORD-101": ("Priya Sharma", "4321", "Out for Delivery", 699, "Prepaid"),
        "ORD-102": ("Rahul Verma", "8890", "Delivered", 499, "Prepaid"),
        "ORD-103": ("Ananya Patel", "1177", "Processing", 850, "COD"),
        "ORD-104": ("Karan Mehta", "5602", "Delivered", 1250, "Prepaid"),
        "ORD-105": ("Sneha Iyer", "7345", "Shipped", 2799, "Prepaid"),
        "ORD-106": ("Imran Khan", "2468", "Delivered", 450, "COD"),
    }
    for order_id, (name, last4, status, value, payment) in expected.items():
        o = orders[order_id]
        assert (o["customer_name"], o["phone_last4"], o["status"], o["value_inr"], o["payment_method"]) == (
            name,
            last4,
            status,
            value,
            payment,
        )


def test_delivery_times_are_relative_to_now(orders):
    assert orders["ORD-102"]["delivered_at"] == NOW - timedelta(days=14)
    assert orders["ORD-104"]["delivered_at"] == NOW - timedelta(days=3)
    assert orders["ORD-106"]["delivered_at"] == NOW - timedelta(days=1)


def test_order_103_placed_three_hours_ago(orders):
    assert orders["ORD-103"]["ordered_at"] == NOW - timedelta(hours=3)


def test_upcoming_deliveries_are_in_the_future(orders):
    assert orders["ORD-105"]["expected_delivery_at"] == NOW + timedelta(days=2)


def test_order_101_note_is_exact_and_matches_the_timestamp(orders):
    assert orders["ORD-101"]["notes"] == "Expected by 6 PM today"
    assert orders["ORD-101"]["expected_delivery_at"] == datetime(2025, 6, 15, 18, 0, tzinfo=IST)


def test_only_delivered_orders_have_delivered_at(orders):
    for o in orders.values():
        assert (o["delivered_at"] is not None) == (o["status"] == "Delivered")


def test_dates_move_with_now():
    later = NOW + timedelta(days=30)
    a = {o["order_id"]: o for o in build_orders(NOW)}
    b = {o["order_id"]: o for o in build_orders(later)}
    assert b["ORD-102"]["delivered_at"] - a["ORD-102"]["delivered_at"] == timedelta(days=30)


def test_no_order_starts_cancelled(orders):
    assert all(o["status"] != "Cancelled" and o["cancelled_at"] is None for o in orders.values())


def test_naive_datetime_is_rejected():
    with pytest.raises(ValueError):
        build_orders(datetime(2025, 6, 15, 12, 0))
