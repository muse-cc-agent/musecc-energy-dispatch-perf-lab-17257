#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1
if [ "${ALT:-0}" = "1" ]; then
  git apply solution/alt_impl.patch
  echo "alt implementation applied"
else
  git apply solution/reference.patch
  echo "reference implementation applied"
fi
PYTHONPATH=app python3 -B -m gridguard bench --records 20000 --seed 17257
