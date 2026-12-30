"""schema.sql's reset_demo_orders() is the source of the seed data; seed_data.py mirrors it for offline tests.

This reads the VALUES block of the SQL function and checks that it describes the same six orders,
so the two cannot drift apart without a test failing.
"""

import re
from datetime import datetime, timedelta, timezone
from importlib import resources

from aura_agent import db
from aura_agent.seed_data import ORDER_COLUMNS, build_orders

NOW = datetime(2025, 6, 15, 12, 0, tzinfo=timezone.utc)
FIELD = re.compile(r"""'((?:[^']|'')*)'|(NULL)|(\d+)|(now\(\)(?: [-+] interval '\d+ \w+')?)|(six_pm_ist)""")
INTERVAL = re.compile(r"now\(\)(?: ([-+]) interval '(\d+) (\w+)')?")


def sql_rows() -> list[list]:
    sql = resources.files("aura_agent").joinpath("schema.sql").read_text(encoding="utf-8")
    block = sql.split("-- BEGIN DEMO ORDERS")[1].split("-- END DEMO ORDERS")[0]
    rows = []
    for line in block.strip().splitlines():
        fields = []
        for match in FIELD.finditer(line):
            text, null, number, moment, six_pm = match.groups()
            if text is not None:
                fields.append(text.replace("''", "'"))
            elif null:
                fields.append(None)
            elif number:
                fields.append(int(number))
            else:
                fields.append(moment or six_pm)
        rows.append(fields)
    return rows


def offset(expression: str | None) -> timedelta | None:
    """'now() - interval '3 days'' -> -3 days. None stays None."""
    if expression is None:
        return None
    if expression == "six_pm_ist":
        return "6 PM IST"
    sign, amount, unit = INTERVAL.fullmatch(expression).groups()
    delta = timedelta(**{unit: int(amount)}) if amount else timedelta(0)
    return -delta if sign == "-" else delta


def test_sql_function_has_the_same_six_orders_as_the_python_mirror():
    rows = sql_rows()
    mirror = build_orders(NOW)
    assert [r[0] for r in rows] == [o["order_id"] for o in mirror]

    columns = ORDER_COLUMNS  # the SQL column list has the same order, then updated_at
    for row, order in zip(rows, mirror):
        assert len(row) == len(columns) + 1, f"{row[0]}: expected {len(columns)} values plus updated_at"
        for name, value in zip(columns, row):
            if name in ("ordered_at", "expected_delivery_at", "delivered_at", "cancelled_at"):
                if name == "expected_delivery_at" and order["order_id"] == "ORD-101":
                    assert value == "six_pm_ist"
                    continue
                expected = None if order[name] is None else order[name] - NOW
                assert offset(value) == expected, f"{order['order_id']}.{name}"
            else:
                assert value == order[name], f"{order['order_id']}.{name}"


def test_sql_column_list_matches_the_mirror():
    sql = resources.files("aura_agent").joinpath("schema.sql").read_text(encoding="utf-8")
    insert = sql.split("INSERT INTO orders (")[1].split(") VALUES")[0]
    names = [n.strip() for n in insert.split(",")]
    assert names == [*ORDER_COLUMNS, "updated_at"]


class FakeConnection:
    """Records the SQL it is given and answers the reset call like the database would."""

    def __init__(self):
        self.statements = []
        self.committed = False

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql):
        self.statements.append(sql)

    def fetchone(self):
        return {"loaded": 6}

    def commit(self):
        self.committed = True


def test_reset_orders_calls_the_sql_function():
    conn = FakeConnection()
    assert db.reset_orders(conn) == 6
    assert conn.statements == ["SELECT reset_demo_orders() AS loaded"]
    assert conn.committed
