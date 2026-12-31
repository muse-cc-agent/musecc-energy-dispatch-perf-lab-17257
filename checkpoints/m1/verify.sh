#!/bin/sh
# Milestone m1 checkpoint replay. Runs the gate over the fixture
# input and compares reasons and summary fields with expected.json.
set -u
export PYTHONDONTWRITEBYTECODE=1
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(CDPATH= cd -- "$HERE/../.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT INT TERM
PYTHONPATH="$ROOT/app" python3 -B -m gridguard process \
  --config "$HERE/config.json" --orders "$HERE/input.ndjson" \
  > "$TMP/result.json" 2> "$TMP/stderr.txt"
code=$?
if [ "$code" -ne 0 ]; then
  cat "$TMP/stderr.txt"
  echo "checkpoint m1 process failed exit=$code"
  exit 1
fi
python3 -B - "$HERE/expected.json" "$TMP/result.json" <<'PYEOF' > "$TMP/check.txt" 2>&1
import json
import sys
expected = json.load(open(sys.argv[1]))
result = json.load(open(sys.argv[2]))
actual = {
    "reasons": [d["reason"] for d in result["decisions"]],
    "accepted": result["summary"]["accepted"],
    "rejected": result["summary"]["rejected"],
    "total_final_mw": result["summary"]["total_final_mw"],
    "feeder_final_mw": result["summary"]["feeder_final_mw"],
}
print(json.dumps({"milestone": "m1", "matched": actual == expected,
                   "actual": actual}, sort_keys=True))
sys.exit(0 if actual == expected else 1)
PYEOF
code=$?
cat "$TMP/check.txt"
if [ "$code" -ne 0 ]; then
  echo "checkpoint m1 FAILED"
  exit 1
fi
echo "checkpoint m1 ok"
exit 0
