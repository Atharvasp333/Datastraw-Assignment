"""Create the tables and load (or restore) the six demo orders.

Safe to run again: it applies schema.sql, then calls the SQL function reset_demo_orders()
(the same one the web app's "Reset demo data" button calls). Cancelled orders return to
their original state and all dates are recomputed from the current time.
Calls, handoffs and settings are left untouched.

Usage (from the agent folder):  python scripts/seed.py
"""

from __future__ import annotations

import sys

from aura_agent import db
from aura_agent.config import ConfigError


def main() -> int:
    try:
        with db.connect() as conn:
            db.apply_schema(conn)
            count = db.reset_orders(conn)
    except ConfigError as exc:
        print(f"Config error: {exc}")
        return 1
    except Exception as exc:  # database unreachable, bad credentials, etc.
        print(f"Seed failed: {type(exc).__name__}. Check DATABASE_URL and your network.")
        return 1

    print(f"Schema ready. {count} orders loaded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
