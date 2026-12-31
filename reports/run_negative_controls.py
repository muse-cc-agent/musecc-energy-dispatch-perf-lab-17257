#!/usr/bin/env python3
"""Negative controls: partial implementations that must be rejected.

Each control starts from the reference implementation and removes
exactly one guard, the kind of shortcut a rushed solver might
ship. A control is rejected when the behavior suite fails.
"""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402

CONTROLS = {
    "signature_check_omitted": (
        "app/gridguard/engine.py",
        "    if not verify_signature(order, material):",
        "    if False:"),
    "replay_state_omitted": (
        "app/gridguard/engine.py",
        '    if order["nonce"] in work["seen_nonces"]:',
        "    if False:"),
    "ramp_limit_omitted": (
        "app/gridguard/engine.py",
        "            if move_mw(last_mw, setpoint) > ramp * minutes:",
        "            if False:"),
    "audit_redaction_omitted": (
        "app/gridguard/redaction.py",
        '    return text[:2] + "***" + text[-1]',
        "    return text"),
    "capacity_limit_omitted": (
        "app/gridguard/engine.py",
        "    if setpoint > capacity:",
        "    if False:"),
}


def main():
    lines = []
    all_rejected = True
    for name in sorted(CONTROLS):
        rel, old, new = CONTROLS[name]
        tmp, work = make_workspace(patch="solution/reference.patch")
        try:
            target = work / rel
            text = target.read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise RuntimeError("control %s anchor count %d"
                                   % (name, text.count(old)))
            target.write_text(text.replace(old, new, 1), encoding="utf-8")
            outcome = run_suite(work, fast=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rejected = outcome["exit_code"] != 0
        all_rejected = all_rejected and rejected
        line = "%s rejected=%s failures=%d" % (
            name, str(rejected).lower(), outcome["failures"])
        print(line)
        lines.append(line)
    lines.append("controls=%d all_rejected=%s"
                 % (len(CONTROLS), str(all_rejected).lower()))
    (ROOT / "reports" / "rejection_controls.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all_rejected else 1


if __name__ == "__main__":
    sys.exit(main())
