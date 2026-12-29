#!/usr/bin/env python3
"""Mutation testing against the reference engine.

Each mutant is one targeted edit. A mutant counts as detected when
the fast behavior suite fails against it. Bench tests are excluded
here for speed; every dispatch and audit behavior class runs.
"""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402

MUTANTS = [
    ("window_cap_shrunk", "MAX_WINDOW_SECONDS = 14400",
     "MAX_WINDOW_SECONDS = 3599"),
    ("skew_widened", "DEFAULT_SKEW_SECONDS = 300",
     "DEFAULT_SKEW_SECONDS = 3600"),
    ("issued_early_widened", "MAX_ISSUED_EARLY_SECONDS = 86400",
     "MAX_ISSUED_EARLY_SECONDS = 200000"),
    ("retention_days_off", "DEFAULT_RETENTION_DAYS = 2555",
     "DEFAULT_RETENTION_DAYS = 2554"),
    ("redaction_prefix_long", 'return text[:2] + "***" + text[-1]',
     'return text[:3] + "***" + text[-1]'),
    ("redaction_suffix_wrong", 'return text[:2] + "***" + text[-1]',
     'return text[:2] + "***" + text[-2]'),
    ("nonce_floor_lowered", 'if reason is None and len(order["nonce"]) < 8:',
     'if reason is None and len(order["nonce"]) < 3:'),
    ("precision_floor_lowered", "if amount.as_tuple().exponent < -3:",
     "if amount.as_tuple().exponent < -4:"),
    ("negative_floor_lowered", "if not amount.is_finite() or amount < 0:",
     "if not amount.is_finite() or amount < -1:"),
    ("capacity_boundary", 'elif parsed["setpoint"] > capacity:',
     'elif parsed["setpoint"] >= capacity:'),
    ("curtailment_boundary", 'and parsed["setpoint"] > curtailment):',
     'and parsed["setpoint"] >= curtailment):'),
    ("ramp_boundary", "elif abs(parsed[\"setpoint\"] - last_mw) > ramp * minutes:",
     "elif abs(parsed[\"setpoint\"] - last_mw) >= ramp * minutes:"),
    ("maintenance_end_inclusive", "if start and end and start <= moment < end:",
     "if start and end and start <= moment <= end:"),
    ("peak_rounding", '"peak_utilization": round(float(peak), 6),',
     '"peak_utilization": round(float(peak), 3),'),
    ("total_final_overwrite", "total_final += mw", "total_final = mw"),
    ("acceptance_ratio_skew", "round(accepted / total, 6) if total else 0.0",
     "round(accepted / (total + 1), 6) if total else 0.0"),
    ("duplicate_reason", 'reason = "duplicate" if prior == fingerprint else "duplicate_conflict"',
     'reason = "dup" if prior == fingerprint else "duplicate_conflict"'),
    ("replay_reason", 'reason = "replay_nonce"', 'reason = "replayed"'),
    ("signature_reason", 'reason = "bad_signature"', 'reason = "bad_sig"'),
    ("role_reason", 'reason = "unauthorized_role"', 'reason = "no_role"'),
    ("feeder_reason", 'reason = "unknown_feeder"', 'reason = "no_feeder"'),
    ("retired_reason", 'return None, "retired_key"', 'return None, "old_key"'),
    ("expired_reason", 'reason = "expired"', 'reason = "stale"'),
    ("processing_order_reversed",
     "for order in sorted(orders or [], key=_sort_key):",
     "for order in sorted(orders or [], key=_sort_key, reverse=True):"),
    ("nonce_not_recorded", 'work["seen_nonces"].add(order["nonce"])',
     'work["seen_nonces"].discard(order["nonce"])'),
    ("canonical_mw_raw",
     "parts.append(_fmt_mw(parsed) if parsed is not None else str(value))",
     "parts.append(str(value))"),
    ("signature_case_flipped", 'order["signature"].lower()',
     'order["signature"].upper()'),
    ("feeder_final_shifted", "feeder_final[feeder_id] = _fmt_mw(mw)",
     "feeder_final[feeder_id] = _fmt_mw(mw + 1)"),
    ("reason_count_doubled", "by_reason[reason] = by_reason.get(reason, 0) + 1",
     "by_reason[reason] = by_reason.get(reason, 0) + 2"),
    ("state_nonces_dropped", '"seen_nonces": sorted(state["seen_nonces"]),',
     '"seen_nonces": [],'),
    ("last_setpoint_time_shifted", '"at": _fmt_ts(parsed["valid_from"]),',
     '"at": _fmt_ts(parsed["valid_until"]),'),
    ("group_cap_boundary", "if projected > cap:", "if projected >= cap:"),
    ("derating_boundary", "and parsed[\"setpoint\"] > cap)(", "and parsed[\"setpoint\"] >= cap)("),
    ("key_expiry_boundary", "if moment is not None and moment > deadline:",
     "if moment is not None and moment >= deadline:"),
    ("role_gate_inverted", 'if reason is None and order["operator_role"] not in allowed_roles:',
     'if reason is None and order["operator_role"] in allowed_roles:'),
]


def main():
    tmp, work = make_workspace(patch="solution/reference.patch")
    results = []
    try:
        engine_path = work / "app" / "gridguard" / "engine.py"
        original = engine_path.read_text(encoding="utf-8")
        for name, old, new in MUTANTS:
            if original.count(old) < 1:
                results.append({"mutant": name, "status": "not_applied",
                                "detected": False})
                print("%s NOT_APPLIED" % name)
                continue
            engine_path.write_text(original.replace(old, new, 1),
                                   encoding="utf-8")
            outcome = run_suite(work, fast=True)
            detected = outcome["exit_code"] != 0
            results.append({"mutant": name, "detected": detected,
                            "exit_code": outcome["exit_code"],
                            "tests_ran": outcome["tests_ran"],
                            "failures": outcome["failures"],
                            "elapsed_s": outcome["elapsed_s"]})
            print("%s detected=%s failures=%d"
                  % (name, str(detected).lower(), outcome["failures"]))
        engine_path.write_text(original, encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    detected = sum(1 for row in results if row["detected"])
    report = {
        "mutants_total": len(results),
        "mutants_detected": detected,
        "detection_rate": round(detected / len(results), 6) if results else 0.0,
        "results": results,
    }
    (ROOT / "reports" / "mutation_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("mutants=%d detected=%d rate=%.4f"
          % (len(results), detected, report["detection_rate"]))
    return 0 if detected == len(results) and len(results) >= 24 else 1


if __name__ == "__main__":
    sys.exit(main())
