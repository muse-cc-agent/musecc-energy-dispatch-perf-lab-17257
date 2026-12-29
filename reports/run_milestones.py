#!/usr/bin/env python3
"""Replay the M1 to M4 checkpoints against the reference engine.

Each checkpoint directory holds config.json, input.ndjson, and
expected.json with the decision reasons and summary fields recorded
when the checkpoint was built. Replay recomputes them in a throwaway
copy with the reference patch applied and compares exactly.
"""

import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT, make_workspace  # noqa: E402


def main():
    tmp, work = make_workspace(patch="solution/reference.patch")
    rows = []
    try:
        sys.path.insert(0, str(work / "app"))
        for module in list(sys.modules):
            if module == "gridguard" or module.startswith("gridguard."):
                del sys.modules[module]
        from gridguard import process_orders
        dag = json.loads((ROOT / "milestones" / "DAG.json").read_text(
            encoding="utf-8"))
        for node in dag["milestones"]:
            checkpoint_dir = node.get(
                "checkpoint_dir", "checkpoints/" + node["checkpoint"])
            checkpoint = ROOT / checkpoint_dir
            config = json.loads((checkpoint / "config.json").read_text(
                encoding="utf-8"))
            orders = [json.loads(line) for line in
                      (checkpoint / "input.ndjson").read_text(
                          encoding="utf-8").splitlines() if line.strip()]
            expected = json.loads((checkpoint / "expected.json").read_text(
                encoding="utf-8"))
            started = time.perf_counter()
            result = process_orders(orders, config)
            wait_ms = round((time.perf_counter() - started) * 1000, 3)
            actual = {
                "reasons": [d["reason"] for d in result["decisions"]],
                "accepted": result["summary"]["accepted"],
                "rejected": result["summary"]["rejected"],
                "total_final_mw": result["summary"]["total_final_mw"],
                "feeder_final_mw": result["summary"]["feeder_final_mw"],
            }
            matched = actual == expected
            rows.append({"milestone_id": node["id"],
                         "checkpoint": node["checkpoint"],
                         "checkpoint_dir": checkpoint_dir,
                         "orders": len(orders), "matched": matched,
                         "wait_ms": wait_ms, "actual": actual})
            print("%s matched=%s orders=%d wait_ms=%.3f"
                  % (node["id"], str(matched).lower(), len(orders), wait_ms))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    report = {"milestones": rows,
              "all_matched": all(row["matched"] for row in rows)}
    (ROOT / "reports" / "milestones_report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if report["all_matched"] and len(rows) == 4 else 1


if __name__ == "__main__":
    sys.exit(main())
