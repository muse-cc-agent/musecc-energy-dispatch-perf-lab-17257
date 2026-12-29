# GridGuard energy dispatch order gate

A Harbor style long horizon task: harden a feeder dispatch order
gate that verifies signed setpoint orders against key status, role
policy, replay state, feeder capacity, ramp limits, maintenance
windows, and curtailment caps, with redacted audit output.

Performance targets frame the work. The seeded bench processes
20000 signed orders across eight feeders and must finish inside
5 seconds with peak resident memory under 128 MB. Output is
deterministic for a fixed seed, and megawatt arithmetic is exact
Decimal work at three decimal places.

## Layout

1. app/gridguard holds the baseline gate and the command line entry.
2. instruction.md is the full task contract for a solver.
3. tests holds the behavior suite, bench checks, and audit checks.
4. solution holds solve.sh plus reference and alternative patches.
5. reports holds the verification runners and measured evidence.
6. milestones and checkpoints hold the M1 to M4 dependency graph,
   trace, and replayable checkpoint inputs with expected outputs.
7. docs/PROVENANCE.md records sources, licenses, and the training
   and evaluation grant.

## Verify

Clone the repository, then run the verification entrypoint. It runs
the suite against the baseline, the reference patch, and the
alternative patch, then negative controls, milestone replay, the
isolated model trial, the compliance scan, and mutation testing,
and finally rebuilds and checks reports/SHA256SUMS. Unified diffs
are applied by a pure Python applier in reports/_harness.py and
the manifest is rebuilt by walking the tree, so verification needs
no version control or diff binaries and runs in a bare
python:3.12-slim container. Each milestone in milestones/DAG.json
names its replay directory explicitly as checkpoint_dir
checkpoints/m1 through checkpoints/m4 at the repository root.

```bash
bash scripts/verify_task.sh
sha256sum -c reports/SHA256SUMS
```

The solve container carries only the application workspace. The
verify container adds tests, solution, reports, milestones, and
checkpoints. Both run with no network. The runtime is Python 3.12
standard library only, so the image builds offline once the base
image is present.

```bash
docker compose build
docker compose run --rm solve
docker compose run --rm verify
```

## Gate behavior

Orders are processed sorted by valid_from then order_id, and the
first failing gate fixes the rejection reason. The priority runs
from malformed shape through unknown feeder, unauthorized role,
unknown or retired key, and bad signature, then validity window
checks, duplicate and replay state, maintenance windows,
curtailment cap, derating cap, feeder capacity, substation group
cap, stale order, and ramp limit. Key entries may also carry a
not_after deadline.
Rejected orders consume neither order identifier nor nonce, and
accepted state round trips through JSON so replay, duplicate, and
ramp checks survive across batches.

The reference implementation and the alternative staged pipeline in
solution/alt_impl.patch both pass the same 64 test behavior suite.
The baseline fails 44 of those tests. Five partial implementations
missing one guard each are rejected, and 35 targeted mutants of the
reference engine are all detected. Measured evidence for each claim
lives under reports, including the seeded bench log in
reports/bench_run.txt.
