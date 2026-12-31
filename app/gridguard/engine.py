"""GridGuard dispatch order gate.

Orders arrive as signed setpoint requests for named feeders. The
gate reads each order, records a decision and an audit row, tracks
the last accepted setpoint per feeder, and folds the batch into a
summary with utilization and retention figures. Megawatt amounts
stay in Decimal form from parsing to summary.
"""

from . import bench as bench_module
from .audit import audit_row, decision_row, status_for
from .canonical import (canonical_payload, order_fingerprint, sign_order,
                        verify_signature)
from .compliance import build_summary
from .compliance import compliance_report as _compliance_report
from .config import normalize_config
from .errors import ACCEPTED, describe_reason
from .gates import feeder_limits
from .logging_setup import get_logger, log_event
from .redaction import redact_operator
from .state import load_state, public_state, record_accepted
from .validation import parsed_fields, shape_problem

__all__ = ["DispatchEngine", "bench", "canonical_payload",
           "compliance_report", "process_orders", "redact_operator",
           "sign_order"]


def process_orders(orders, config, state=None):
    """Process one batch of dispatch orders against a config."""
    cfg = normalize_config(config)
    work = load_state(state)
    decisions = []
    audit = []
    by_reason = {}
    accepted = 0
    logger = get_logger()
    for order in orders or []:
        parsed = parsed_fields(order)
        problem = shape_problem(order)
        reason = problem if problem is not None else ACCEPTED
        status = status_for(reason)
        if reason == ACCEPTED:
            accepted += 1
            setpoint = parsed.get("setpoint")
            valid_from = parsed.get("valid_from")
            if setpoint is not None and valid_from is not None:
                record_accepted(work, order, order_fingerprint(order),
                                setpoint, valid_from)
            elif isinstance(order, dict) and order.get("feeder_id"):
                feeder_limits(cfg, order.get("feeder_id"))
        else:
            by_reason[reason] = by_reason.get(reason, 0) + 1
        decisions.append(decision_row(order, status, reason, parsed))
        audit.append(audit_row(order, status, reason, parsed))
    summary = build_summary(cfg, decisions, by_reason, accepted,
                            work["last_setpoint"])
    log_event(logger, "process_orders", total=summary["total"],
              accepted=accepted, rejected=summary["rejected"])
    return {"decisions": decisions, "summary": summary, "audit": audit,
            "state": public_state(work)}


def compliance_report(result, config=None):
    """Derive the compliance view from a batch result."""
    return _compliance_report(result, config)


def bench(records=20000, seed=17257):
    """Run the seeded synthetic bench through the gate."""
    return bench_module.run_bench(records, seed, process_orders)


def reason_description(reason):
    """Return the operator facing sentence for a reason code."""
    return describe_reason(reason)


def signature_matches(order, key_material):
    """Return True when an order signature matches key material."""
    return verify_signature(order, key_material)


class DispatchEngine:
    """Stateful gate holding config and resumable state."""

    def __init__(self, config, state=None):
        self.config = normalize_config(config)
        self._state = state

    @property
    def state(self):
        return self._state

    def process(self, orders):
        result = process_orders(orders, self.config, self._state)
        self._state = result["state"]
        return result

    def compliance(self, result):
        return compliance_report(result, self.config)
