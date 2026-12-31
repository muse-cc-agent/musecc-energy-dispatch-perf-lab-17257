"""Batch summary and compliance reporting.

The summary is the numeric face of a batch: totals, rejection
reasons, final feeder setpoints, peak utilization, retention, and
the redacted field list. The compliance report derives ratios and
counts from a finished result for auditors.
"""

from .config import retention_days
from .metrics import feeder_final_mw, peak_utilization, total_final_mw
from .mwmath import format_mw
from .redaction import redacted_fields


def build_summary(config, decisions, by_reason, accepted, last_setpoint):
    """Build the summary mapping for one processed batch."""
    return {
        "total": len(decisions),
        "accepted": accepted,
        "rejected": len(decisions) - accepted,
        "by_reason": dict(by_reason),
        "feeder_final_mw": feeder_final_mw(last_setpoint),
        "total_final_mw": format_mw(total_final_mw(last_setpoint)),
        "peak_utilization": peak_utilization(config, last_setpoint),
        "audit_retention_days": retention_days(config),
        "redacted_fields": redacted_fields(),
    }


def compliance_report(result, config=None):
    """Derive the compliance view from a process_orders result."""
    result = result or {}
    summary = result.get("summary") or {}
    total = int(summary.get("total", 0))
    accepted = int(summary.get("accepted", 0))
    return {
        "total": total,
        "accepted": accepted,
        "rejected": int(summary.get("rejected", 0)),
        "acceptance_ratio": round(accepted / total, 6) if total else 0.0,
        "by_reason": dict(summary.get("by_reason") or {}),
        "audit_entries": len(result.get("audit") or []),
        "audit_retention_days": summary.get(
            "audit_retention_days", retention_days(config or {})),
        "redacted_fields": list(summary.get("redacted_fields") or []),
        "total_final_mw": summary.get("total_final_mw", "0.000"),
        "peak_utilization": summary.get("peak_utilization", 0.0),
    }
