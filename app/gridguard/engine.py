"""GridGuard dispatch order gate, initial version.

Known gaps tracked for the hardening pass: order signatures are not
verified against the key ring, replay and duplicate state is not kept,
feeder capacity and ramp limits are not enforced, and audit entries
still carry the raw operator identifier. Setpoints go through float,
which can drift on three decimal megawatt values.
"""

import hashlib
import json
import random
import resource
import time
from datetime import datetime, timedelta, timezone


def canonical_payload(order):
    return "|".join(str(order.get(field)) for field in sorted(order)
                    if field != "signature")


def sign_order(order, key_material):
    return hashlib.sha256(canonical_payload(order).encode("utf-8")).hexdigest()


def redact_operator(operator_id):
    return str(operator_id or "")


def process_orders(orders, config, state=None):
    config = config or {}
    decisions = []
    audit = []
    feeder_final = {}
    accepted = 0
    by_reason = {}
    for order in orders or []:
        if not isinstance(order, dict) or "order_id" not in order:
            decisions.append({"order_id": "unknown", "feeder_id": None,
                              "status": "rejected", "reason": "malformed",
                              "setpoint_mw": None, "valid_from": None})
            by_reason["malformed"] = by_reason.get("malformed", 0) + 1
            continue
        accepted += 1
        mw = float(order.get("setpoint_mw") or 0)
        feeder_final[order.get("feeder_id")] = "%.3f" % mw
        decisions.append({
            "order_id": order.get("order_id"),
            "feeder_id": order.get("feeder_id"),
            "status": "accepted",
            "reason": "accepted",
            "setpoint_mw": "%.3f" % mw,
            "valid_from": order.get("valid_from"),
        })
        audit.append({
            "order_id": order.get("order_id"),
            "feeder_id": order.get("feeder_id"),
            "operator_redacted": order.get("operator_id"),
            "status": "accepted",
            "reason": "accepted",
            "valid_from": order.get("valid_from"),
        })
    total = sum(float(v) for v in feeder_final.values())
    summary = {
        "total": len(decisions),
        "accepted": accepted,
        "rejected": len(decisions) - accepted,
        "by_reason": by_reason,
        "feeder_final_mw": feeder_final,
        "total_final_mw": "%.3f" % total,
        "peak_utilization": 0.0,
        "audit_retention_days": int(config.get("audit_retention_days", 2555)),
        "redacted_fields": [],
    }
    return {"decisions": decisions, "summary": summary, "audit": audit,
            "state": {"seen_nonces": [], "seen_orders": {},
                      "last_setpoint": {}}}


def compliance_report(result, config=None):
    summary = result.get("summary") or {}
    total = summary.get("total", 0)
    return {
        "total": total,
        "accepted": summary.get("accepted", 0),
        "rejected": summary.get("rejected", 0),
        "acceptance_ratio": round(summary.get("accepted", 0) / total, 6) if total else 0.0,
        "by_reason": summary.get("by_reason", {}),
        "audit_entries": len(result.get("audit") or []),
        "audit_retention_days": summary.get("audit_retention_days", 2555),
        "redacted_fields": summary.get("redacted_fields", []),
        "total_final_mw": summary.get("total_final_mw", "0.000"),
        "peak_utilization": summary.get("peak_utilization", 0.0),
    }


class DispatchEngine:
    def __init__(self, config, state=None):
        self.config = config or {}
        self._state = state

    @property
    def state(self):
        return self._state

    def process(self, orders):
        result = process_orders(orders, self.config, self._state)
        self._state = result["state"]
        return result


def bench(records=20000, seed=17257):
    if not isinstance(records, int) or isinstance(records, bool) or records <= 0:
        raise ValueError("records must be a positive integer")
    rng = random.Random(seed)
    base = datetime(2027, 1, 1, tzinfo=timezone.utc)
    orders = []
    for i in range(records):
        start = base + timedelta(minutes=i // 8)
        orders.append({
            "order_id": "bench-%d" % i,
            "feeder_id": "F%02d" % (i % 8 + 1),
            "operator_id": "operator-bench",
            "operator_role": "dispatcher",
            "issued_at": (start - timedelta(seconds=60)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "valid_from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "valid_until": (start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "setpoint_mw": "%.3f" % (200 + rng.randint(-20, 20)),
            "nonce": "bench-nonce-%d-%d" % (seed, i),
            "key_id": "bench-key",
            "signature": "",
        })
    started = time.perf_counter()
    result = process_orders(orders, {})
    elapsed = time.perf_counter() - started
    checksum = hashlib.sha256(json.dumps(
        result["decisions"], sort_keys=True).encode("utf-8")).hexdigest()
    peak_kb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {
        "records": records,
        "seed": seed,
        "accepted": result["summary"]["accepted"],
        "rejected": result["summary"]["rejected"],
        "seconds": round(elapsed, 6),
        "records_per_second": round(records / elapsed, 2) if elapsed else 0.0,
        "peak_rss_mb": round(peak_kb / 1024, 3),
        "checksum": checksum,
    }
