#!/usr/bin/env python3
"""Negative controls: partial implementations that must be rejected.

Each control starts from the reference engine and removes exactly one
guard, the kind of shortcut a rushed solver might ship. A control is
rejected when the behavior suite fails against it.
"""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402

def reference_text():
    tmp, work = make_workspace(patch="solution/reference.patch")
    try:
        return (work / "app" / "gridguard" / "engine.py").read_text(
            encoding="utf-8")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def build_controls():
    text = reference_text()
    controls = {
        "signature_check_omitted": text.replace(
            'if not hmac.compare_digest(expected, order["signature"].lower()):',
            "if False:"),
        "replay_state_omitted": text.replace(
            'elif order["nonce"] in work["seen_nonces"]:',
            "elif False:"),
        "ramp_limit_omitted": text.replace(
            'elif abs(parsed["setpoint"] - last_mw) > ramp * minutes:',
            "elif False:"),
        "audit_redaction_omitted": text.replace(
            'return text[:2] + "***" + text[-1]',
            "return text"),
        "capacity_limit_omitted": text.replace(
            'elif parsed["setpoint"] > capacity:',
            "elif False:"),
    }
    for name, body in controls.items():
        if body == text:
            raise RuntimeError("control %s did not change the engine" % name)
    return controls


CONTROLS = None


def main():
    global CONTROLS
    CONTROLS = build_controls()
    lines = []
    all_rejected = True
    for name in sorted(CONTROLS):
        tmp, work = make_workspace(engine_text=CONTROLS[name])
        try:
            result = run_suite(work, fast=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        rejected = result["exit_code"] != 0
        all_rejected = all_rejected and rejected
        line = ("%s rejected=%s exit=%d tests=%d failures=%d elapsed_s=%.3f"
                % (name, str(rejected).lower(), result["exit_code"],
                   result["tests_ran"], result["failures"],
                   result["elapsed_s"]))
        print(line)
        lines.append(line)
    lines.append("controls=%d all_rejected=%s"
                 % (len(CONTROLS), str(all_rejected).lower()))
    (ROOT / "reports" / "rejection_controls.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    return 0 if all_rejected else 1


if __name__ == "__main__":
    sys.exit(main())
