#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
patch -p1 < solution/reference.patch
echo "reference implementation applied"
PYTHONPATH=app python3 -m gridguard bench --records 20000 --seed 17257
