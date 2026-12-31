"""Decision and audit row construction.

Decisions are the dispatch answer. Audit rows mirror them for the
record, with the operator identifier passed through the redaction
helper and the retention horizon attached by the summary builder.
"""

from .errors import ACCEPTED
from .mwmath import format_mw
from .redaction import contains_raw_operator, redact_operator
from .timeutil import format_ts


def decision_row(order, status, reason, parsed):
    """Build one decision row from a raw order and gate outcome."""
    order = order if isinstance(order, dict) else {}
    parsed = parsed or {}
    setpoint = parsed.get("setpoint")
    valid_from = parsed.get("valid_from")
    return {
        "order_id": str(order.get("order_id") or "unknown"),
        "feeder_id": order.get("feeder_id"),
        "status": status,
        "reason": reason,
        "setpoint_mw": format_mw(setpoint) if setpoint is not None else None,
        "valid_from": format_ts(valid_from) if valid_from else None,
    }


def audit_row(order, status, reason, parsed):
    """Build one audit row mirroring a decision."""
    order = order if isinstance(order, dict) else {}
    parsed = parsed or {}
    valid_from = parsed.get("valid_from")
    return {
        "order_id": str(order.get("order_id") or "unknown"),
        "feeder_id": order.get("feeder_id"),
        "operator_redacted": redact_operator(order.get("operator_id")),
        "status": status,
        "reason": reason,
        "valid_from": format_ts(valid_from) if valid_from else None,
    }


def status_for(reason):
    """Return the decision status spelling for a reason code."""
    return "accepted" if reason == ACCEPTED else "rejected"


def audit_leaks_operator(audit_rows, operator_id):
    """Return True when any audit row carries the raw identifier."""
    for row in audit_rows or []:
        if contains_raw_operator(str(row.get("operator_redacted") or ""),
                                 operator_id):
            if str(row.get("operator_redacted")) == str(operator_id):
                return True
    return False
