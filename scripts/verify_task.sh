#!/usr/bin/env bash
# Full local verification. Runs the suite against the baseline (must
# fail), the reference patch and the alternative patch (must pass),
# then negative controls, milestone replay, the isolated model
# trial, the compliance scan, and mutation testing. Finally it
# rebuilds reports/SHA256SUMS and checks every entry.
set -uo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
fail=0

run_variant() {
  name="$1"; patch_file="$2"; expect="$3"; outfile="$4"
  tmp="$(mktemp -d)"
  cp -r "$ROOT/app" "$ROOT/tests" "$tmp/"
  if [ -n "$patch_file" ]; then
    (cd "$tmp" && patch -p1 -s < "$ROOT/$patch_file") || { echo "$name patch failed"; fail=1; }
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
(cd "$bench_tmp" && patch -p1 -s < "$ROOT/solution/reference.patch") || fail=1
(cd "$bench_tmp" && PYTHONPATH=app PYTHONDONTWRITEBYTECODE=1 python3 -m gridguard bench --records 20000 --seed 17257) > "$ROOT/reports/bench_run.txt" 2>&1 || fail=1
cat "$ROOT/reports/bench_run.txt"
rm -rf "$bench_tmp"

python3 reports/run_negative_controls.py || fail=1
python3 reports/run_milestones.py || fail=1
python3 reports/run_model_trial.py || fail=1
python3 reports/run_compliance.py || fail=1
python3 reports/run_mutants.py || fail=1

python3 - <<'PY'
import hashlib
import subprocess
from pathlib import Path

root = Path.cwd()
manifest = "reports/SHA256SUMS"
rels = []
proc = subprocess.run(
    ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
    capture_output=True)
if proc.returncode == 0 and proc.stdout:
    rels = sorted(p.decode() for p in proc.stdout.split(b"\x00") if p)
if not rels:
    rels = sorted(
        fp.relative_to(root).as_posix()
        for fp in root.rglob("*") if fp.is_file()
        and "__pycache__" not in fp.parts
        and ".git" not in fp.parts)
entries = []
for rel in rels:
    if rel == manifest or rel.startswith(".git/"):
        continue
    fp = root / rel
    if fp.is_file():
        entries.append("%s  %s" % (hashlib.sha256(fp.read_bytes()).hexdigest(), rel))
Path(manifest).write_text("\n".join(entries) + "\n", encoding="utf-8")
print("SHA256SUMS entries=%d" % len(entries))
PY
sha256sum -c reports/SHA256SUMS > /tmp/gridguard-sha-check.txt 2>&1 || fail=1
grep -c ": OK" /tmp/gridguard-sha-check.txt || true
echo "verify_task fail=$fail"
exit "$fail"
