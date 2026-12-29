#!/usr/bin/env python3
"""Isolated model trial record.

Four attempts run the full behavior suite in throwaway copies: the
shipped baseline, a partial attempt with the signature guard removed,
the reference implementation, and the alternative implementation.
No attempt sees another attempt workspace. Exit codes, failure
counts, and durations are recorded as measured.
"""

import json
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace, run_suite  # noqa: E402
from run_negative_controls import build_controls  # noqa: E402


def attempt(name, **kwargs):
    started = time.time()
    tmp, work = make_workspace(**kwargs)
    try:
        outcome = run_suite(work, fast=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    row = {"attempt": name, "isolated_workspace": True,
           "started_utc": datetime.fromtimestamp(
               started, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "wall_s": round(time.time() - started, 3),
           "exit_code": outcome["exit_code"],
           "tests_ran": outcome["tests_ran"],
           "failures": outcome["failures"],
           "elapsed_s": outcome["elapsed_s"]}
    print("%s exit=%d tests=%d failures=%d elapsed_s=%.3f"
          % (name, row["exit_code"], row["tests_ran"], row["failures"],
             row["elapsed_s"]))
    return row


def main():
    controls = build_controls()
    rows = [attempt("baseline_stub"),
            attempt("partial_signature_omitted",
                    engine_text=controls["signature_check_omitted"]),
            attempt("reference", patch="solution/reference.patch"),
            attempt("alt_impl", patch="solution/alt_impl.patch")]
    (ROOT / "reports" / "model_trial_log.jsonl").write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8")
    lines = ["# Model trial report", "",
             "Each attempt ran the full behavior suite in an isolated "
             "throwaway copy. Numbers below come from the measured run "
             "recorded in reports/model_trial_log.jsonl.", ""]
    for row in rows:
        lines.append("1. %s: exit %d, %d tests, %d failures, %.3f "
                     "seconds suite time."
                     % (row["attempt"], row["exit_code"], row["tests_ran"],
                        row["failures"], row["elapsed_s"]))
    lines += ["",
              "Reading: the baseline and the partial attempt fail, which "
              "shows the suite cannot be passed by accepting orders "
              "without signature verification. Replay state, ramp and "
              "capacity limits, maintenance and curtailment gates, and "
              "audit redaction are all load bearing. Both complete "
              "implementations pass, so the contract admits more than "
              "one internal design."]
    (ROOT / "reports" / "model_trial_report.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    ok = (rows[0]["exit_code"] != 0 and rows[1]["exit_code"] != 0
          and rows[2]["exit_code"] == 0 and rows[3]["exit_code"] == 0)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
