#!/usr/bin/env python3
"""Mutation testing against the reference implementation.

Each mutant is one targeted edit in one application module. A
mutant counts as detected when the fast behavior suite fails
against it. Bench tests are excluded here for speed; dispatch,
audit, anti cheat, and service classes all run.
"""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402

ENGINE = "app/gridguard/engine.py"
CANONICAL = "app/gridguard/canonical.py"
REDACTION = "app/gridguard/redaction.py"
VALIDATION = "app/gridguard/validation.py"
CONFIG = "app/gridguard/config.py"
GATES = "app/gridguard/gates.py"
STATE = "app/gridguard/state.py"
METRICS = "app/gridguard/metrics.py"
MWMATH = "app/gridguard/mwmath.py"
TIMEUTIL = "app/gridguard/timeutil.py"

MUTANTS = [
    ("window_cap_shrunk", CONFIG, "MAX_WINDOW_SECONDS = 14400",
     "MAX_WINDOW_SECONDS = 3599"),
    ("skew_widened", CONFIG, "DEFAULT_SKEW_SECONDS = 300",
     "DEFAULT_SKEW_SECONDS = 3600"),
    ("issued_early_widened", CONFIG,
     "MAX_ISSUED_EARLY_SECONDS = 86400",
     "MAX_ISSUED_EARLY_SECONDS = 200000"),
    ("retention_days_off", CONFIG, "DEFAULT_RETENTION_DAYS = 2555",
     "DEFAULT_RETENTION_DAYS = 2554"),
    ("redaction_prefix_long", REDACTION,
     'return text[:2] + "***" + text[-1]',
     'return text[:3] + "***" + text[-1]'),
    ("redaction_suffix_wrong", REDACTION,
     'return text[:2] + "***" + text[-1]',
     'return text[:2] + "***" + text[-2]'),
    ("redaction_short_kept", REDACTION, "    if len(text) <= 3:",
     "    if len(text) <= 1:"),
    ("nonce_floor_lowered", VALIDATION, "MIN_NONCE_LENGTH = 8",
     "MIN_NONCE_LENGTH = 3"),
    ("precision_floor_lowered", MWMATH,
     "    if amount.as_tuple().exponent < -MAX_DECIMALS:",
     "    if amount.as_tuple().exponent < -4:"),
    ("negative_floor_lowered", MWMATH,
     "    if not amount.is_finite() or amount < 0:",
     "    if not amount.is_finite() or amount < -1:"),
    ("capacity_boundary", ENGINE, "    if setpoint > capacity:",
     "    if setpoint >= capacity:"),
    ("curtailment_boundary", ENGINE,
     "            and setpoint > curtailment:",
     "            and setpoint >= curtailment:"),
    ("derating_boundary", ENGINE,
     "    if derating is not None and derating < capacity \\\n"
     "            and setpoint > derating:",
     "    if derating is not None and derating < capacity \\\n"
     "            and setpoint >= derating:"),
    ("ramp_boundary", ENGINE,
     "            if move_mw(last_mw, setpoint) > ramp * minutes:",
     "            if move_mw(last_mw, setpoint) >= ramp * minutes:"),
    ("maintenance_end_inclusive", TIMEUTIL,
     "    return start is not None and end is not None and start <= moment < end",
     "    return start is not None and end is not None and start <= moment <= end"),
    ("peak_rounding", METRICS,
     "    return round(float(peak), 6)",
     "    return round(float(peak), 3)"),
    ("duplicate_reason", ENGINE,
     "        return (DUPLICATE if prior == fingerprint",
     '        return ("dup" if prior == fingerprint'),
    ("replay_reason", ENGINE, "        return REPLAY_NONCE, None",
     '        return "replayed", None'),
    ("signature_reason", ENGINE, "        return BAD_SIGNATURE, None",
     '        return "bad_sig", None'),
    ("role_reason", ENGINE, "        return UNAUTHORIZED_ROLE, None",
     '        return "no_role", None'),
    ("feeder_reason", ENGINE, "        return UNKNOWN_FEEDER, None",
     '        return "no_feeder", None'),
    ("retired_reason", GATES, "            return None, RETIRED_KEY",
     '            return None, "old_key"'),
    ("expired_reason", ENGINE, "        return EXPIRED",
     '        return "stale"'),
    ("processing_order_reversed", ENGINE,
     "    for order in sorted(orders or [], key=_sort_key):",
     "    for order in sorted(orders or [], key=_sort_key, reverse=True):"),
    ("nonce_not_recorded", STATE,
     '    state["seen_nonces"].add(order["nonce"])',
     '    state["seen_nonces"].discard(order["nonce"])'),
    ("canonical_mw_raw", CANONICAL,
     "        return format_mw(parsed) if parsed is not None else str(value)",
     "        return str(value)"),
    ("signature_case_flipped", CANONICAL,
     'str(order.get("signature") or "").lower()',
     'str(order.get("signature") or "").upper()'),
    ("state_nonces_dropped", STATE,
     '        "seen_nonces": sorted(state.get("seen_nonces") or []),',
     '        "seen_nonces": [],'),
    ("group_cap_boundary", ENGINE, "        if projected > cap:",
     "        if projected >= cap:"),
    ("key_expiry_boundary", GATES,
     "            if moment is not None and moment > deadline:",
     "            if moment is not None and moment >= deadline:"),
    ("role_gate_inverted", ENGINE,
     '    if order["operator_role"] not in allowed_roles(cfg):',
     '    if order["operator_role"] in allowed_roles(cfg):'),
    ("window_reason_swapped", ENGINE, "        return WINDOW_TOO_LONG",
     '        return "too_long"'),
    ("stale_reason_swapped", ENGINE, "                return STALE_ORDER",
     '                return "stale"'),
    ("maintenance_reason_swapped", ENGINE,
     "        return MAINTENANCE_WINDOW, None",
     '        return "maintenance", None'),
    ("shape_extra_field_allowed", VALIDATION,
     "    if set(order.keys()) != set(FIELDS):",
     "    if not set(FIELDS).issubset(set(order.keys())):"),
]


def main():
    tmp, work = make_workspace(patch="solution/reference.patch")
    results = []
    try:
        originals = {}
        for _name, rel, _old, _new in MUTANTS:
            if rel not in originals:
                originals[rel] = (work / rel).read_text(encoding="utf-8")
        for name, rel, old, new in MUTANTS:
            original = originals[rel]
            if original.count(old) != 1:
                results.append({"mutant": name, "status": "not_applied",
                                "detected": False})
                print("%s NOT_APPLIED" % name)
                continue
            (work / rel).write_text(original.replace(old, new, 1),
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
            (work / rel).write_text(original, encoding="utf-8")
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
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    print("mutants=%d detected=%d rate=%.4f"
          % (len(results), detected, report["detection_rate"]))
    return 0 if report["detection_rate"] >= 0.95 else 1


if __name__ == "__main__":
    sys.exit(main())
