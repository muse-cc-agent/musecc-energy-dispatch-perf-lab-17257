"""Deterministic synthetic dispatch stream for the bench.

Eight feeders receive one order per minute each, setpoints wander
around a 200 MW centre from a seeded generator, and every order is
signed with the bench key. Same seed, same stream, byte for byte.
No real grid, customer, or operator data appears here.
"""

import random
from datetime import datetime, timedelta, timezone

from .canonical import sign_order
from .config import DEFAULT_RETENTION_DAYS
from .timeutil import format_ts

BENCH_KEY_ID = "bench-key"
BENCH_MATERIAL = "bench-material-17257"
FEEDER_COUNT = 8
CENTRE_MW = 200


def bench_config():
    """Return the dispatch config matching the synthetic stream."""
    return {}


def feeder_id(index):
    """Return the feeder identifier for a zero based index."""
    return "F%02d" % (index % FEEDER_COUNT + 1)


def build_orders(records, seed):
    """Build the seeded synthetic order stream."""
    rng = random.Random(seed)
    base = datetime(2027, 1, 1, tzinfo=timezone.utc)
    orders = []
    for i in range(records):
        start = base + timedelta(minutes=i // FEEDER_COUNT)
        order = {
            "order_id": "bench-%d" % i,
            "feeder_id": feeder_id(i),
            "operator_id": "operator-bench",
            "operator_role": "dispatcher",
            "issued_at": format_ts(start - timedelta(seconds=60)),
            "valid_from": format_ts(start),
            "valid_until": format_ts(start + timedelta(hours=1)),
            "setpoint_mw": "%.3f" % (CENTRE_MW + rng.randint(-20, 20)),
            "nonce": "bench-nonce-%d-%d" % (seed, i),
            "key_id": BENCH_KEY_ID,
            "signature": "",
        }
        order["signature"] = sign_order(order, BENCH_MATERIAL)
        orders.append(order)
    return orders


def retention_hint():
    """Return the retention horizon the bench config carries."""
    return DEFAULT_RETENTION_DAYS
