"""Order shape checks.

An order is a flat dict with a fixed field set. This module reads
the raw mapping and reports the parsed pieces the gate needs, so
the engine works with datetimes and Decimals instead of strings.
"""

from .canonical import FIELDS
from .errors import MALFORMED
from .mwmath import parse_mw
from .timeutil import parse_ts

TEXT_FIELDS = ("order_id", "feeder_id", "operator_id", "operator_role",
               "nonce", "key_id", "signature")
MIN_NONCE_LENGTH = 8


def parsed_fields(order):
    """Return parsed timestamps and setpoint for a raw order."""
    if not isinstance(order, dict):
        return {"issued_at": None, "valid_from": None,
                "valid_until": None, "setpoint": None}
    return {
        "issued_at": parse_ts(order.get("issued_at")),
        "valid_from": parse_ts(order.get("valid_from")),
        "valid_until": parse_ts(order.get("valid_until")),
        "setpoint": parse_mw(order.get("setpoint_mw")),
    }


def shape_problem(order):
    """Return a malformed reason when the order shape is off."""
    if not isinstance(order, dict):
        return MALFORMED
    if not str(order.get("order_id") or "").strip():
        return MALFORMED
    return None


def field_names(order):
    """Return the sorted field names present on a raw order."""
    if not isinstance(order, dict):
        return []
    return sorted(order.keys())


def expected_fields():
    """Return the fixed order field tuple in wire order."""
    return FIELDS
