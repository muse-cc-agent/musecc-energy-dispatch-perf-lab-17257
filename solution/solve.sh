#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONDONTWRITEBYTECODE=1 python3 - <<'PY'
import sys
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "reports"))
from _harness import apply_unified_diff

apply_unified_diff(root, root / "solution" / "reference.patch")
PY
echo "reference implementation applied"
PYTHONPATH=app python3 -m gridguard bench --records 20000 --seed 17257
