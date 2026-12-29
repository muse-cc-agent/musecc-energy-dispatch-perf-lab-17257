#!/usr/bin/env bash
# Full local verification. Runs the suite against the baseline (must
# fail), the reference patch and the alternative patch (must pass),
# then negative controls, milestone replay, the isolated model
# trial, the compliance scan, and mutation testing. Finally it
# rebuilds reports/SHA256SUMS and checks every entry.
# Diffs are applied and the manifest is built in pure Python, so
# this runs in a bare python:3.12-slim container.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
export PYTHONDONTWRITEBYTECODE=1
fail=0

apply_patch() {
  # $1 = target directory, $2 = patch path relative to the repo root
  python3 - "$ROOT" "$1" "$ROOT/$2" <<'PY'
import sys
from pathlib import Path

root, work, patch_file = sys.argv[1:4]
sys.path.insert(0, str(Path(root) / "reports"))
from _harness import apply_unified_diff

apply_unified_diff(Path(work), Path(patch_file))
PY
}

run_variant() {
  name="$1"; patch_file="$2"; expect="$3"; outfile="$4"
  tmp="$(mktemp -d)"
  cp -r "$ROOT/app" "$ROOT/tests" "$tmp/"
  if [ -n "$patch_file" ]; then
    apply_patch "$tmp" "$patch_file" || { echo "$name patch failed"; fail=1; }
  fi
  start=$(date +%s.%N)
  (cd "$tmp" && PYTHONPATH=app PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests) > "$ROOT/$outfile" 2>&1
  code=$?
  end=$(date +%s.%N)
  elapsed=$(python3 -c "print(round($end - $start, 3))")
  echo "$name exit=$code expected=$expect elapsed_s=$elapsed" >> "$ROOT/$outfile"
  echo "$name exit=$code expected=$expect elapsed_s=$elapsed"
  if [ "$expect" = "fail" ] && [ "$code" -eq 0 ]; then fail=1; fi
  if [ "$expect" = "pass" ] && [ "$code" -ne 0 ]; then fail=1; fi
  rm -rf "$tmp"
}

run_variant nop "" fail reports/nop_run.txt
run_variant oracle solution/reference.patch pass reports/oracle_run.txt
run_variant alt_impl solution/alt_impl.patch pass reports/alt_run.txt

bench_tmp="$(mktemp -d)"
cp -r "$ROOT/app" "$bench_tmp/"
apply_patch "$bench_tmp" solution/reference.patch || fail=1
(cd "$bench_tmp" && PYTHONPATH=app PYTHONDONTWRITEBYTECODE=1 python3 -m gridguard bench --records 20000 --seed 17257) > "$ROOT/reports/bench_run.txt" 2>&1 || fail=1
cat "$ROOT/reports/bench_run.txt"
rm -rf "$bench_tmp"

python3 reports/run_negative_controls.py || fail=1
python3 reports/run_milestones.py || fail=1
python3 reports/run_model_trial.py || fail=1
python3 reports/run_compliance.py || fail=1
python3 reports/run_mutants.py || fail=1

python3 - <<'PY' || fail=1
import hashlib
import sys
from pathlib import Path

root = Path.cwd()
manifest = "reports/SHA256SUMS"
skip_dirs = {".git", "__pycache__", ".pytest_cache", ".venv"}
rels = sorted(
    fp.relative_to(root).as_posix()
    for fp in root.rglob("*")
    if fp.is_file()
    and not skip_dirs.intersection(fp.relative_to(root).parts)
    and fp.suffix != ".pyc"
    and fp.relative_to(root).as_posix() != manifest)
entries = []
for rel in rels:
    digest = hashlib.sha256((root / rel).read_bytes()).hexdigest()
    entries.append("%s  %s" % (digest, rel))
Path(manifest).write_text("\n".join(entries) + "\n", encoding="utf-8")
print("SHA256SUMS entries=%d" % len(entries))

checked = 0
for line in Path(manifest).read_text(encoding="utf-8").splitlines():
    digest, rel = line.split("  ", 1)
    actual = hashlib.sha256((root / rel).read_bytes()).hexdigest()
    if actual != digest:
        print("SHA256SUMS mismatch: %s" % rel)
        sys.exit(1)
    checked += 1
print("SHA256SUMS checked_ok=%d" % checked)
PY
echo "verify_task fail=$fail"
exit "$fail"
