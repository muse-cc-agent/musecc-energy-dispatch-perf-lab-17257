# GridGuard energy dispatch order gate

A Harbor style long horizon task at version 3.0.0: harden a feeder
dispatch order gate that verifies signed setpoint orders against
key status, role policy, replay state, feeder capacity, ramp
limits, maintenance windows, and curtailment caps, with redacted
audit output, real PostgreSQL persistence, real Redis caching, and
a real HTTP service.

Performance targets frame the work. The seeded bench processes
20000 signed orders across eight feeders and must finish inside
5 seconds with peak resident memory under 128 MB. Output is
deterministic for a fixed seed, and megawatt arithmetic is exact
Decimal work at three decimal places.

## Layout

1. app/gridguard holds the gate modules, store, cache, HTTP
   service, and command line entry.
2. instruction.md is the full task contract for a solver.
3. db/init holds the single PostgreSQL schema file.
4. fixtures holds the synthetic demo config and sample orders.
5. tests holds the behavior suite, bench checks, service checks,
   live integration checks, and audit checks.
6. solution holds solve.sh plus reference and alternative patches.
   solve.sh applies the reference patch by default and the
   alternative patch when ALT=1 is set.
7. reports holds the verification runners and measured evidence.
8. milestones and checkpoints hold the M1 to M4 dependency graph
   and replayable checkpoint inputs with expected outputs.
9. LICENSE_AND_PROVENANCE.md and docs/PROVENANCE.md record sources,
   licenses, and the training and evaluation grant.

## Infrastructure

requirements.lock pins pg8000 1.31.2 and redis 5.2.1 with their
transitive dependencies, all under permissive licenses with zero
copyleft. The Dockerfile installs the lock file and packages only
requirements.lock, the app source, db/init, fixtures, and
instruction.md. Compose orchestrates db on postgres:16.4-alpine
with a pg_isready probe, cache on redis:7.2-alpine with a
redis-cli ping probe, api running the long lived serve command
with the app source bind mounted read only and a /health probe
that checks Postgres SELECT 1 plus Redis PING, solve with only the
starter source and no network, and verify waiting on db, cache,
and api health before running the live integration suite and then
the full suite against the mounted code. All services share an
internal bridge network.

```bash
docker compose build
docker compose run --rm solve
docker compose run --rm verify
```

## Verify locally

The offline verification entrypoint runs the suite against the
baseline, the reference patch, and the alternative patch, then
negative controls, milestone replay, the compliance scan, and
mutation testing, and finally rebuilds and checks
reports/SHA256SUMS.

```bash
bash scripts/verify_task.sh
sha256sum -c reports/SHA256SUMS
```

## Gate behavior

Orders are processed sorted by valid_from then order_id, and the
first failing gate fixes the rejection reason. The priority runs
from malformed shape through unknown feeder, unauthorized role,
unknown or retired key, and bad signature, then validity window
checks, duplicate and replay state, maintenance windows,
curtailment cap, derating cap, feeder capacity, substation group
cap, stale order, and ramp limit. Key entries may also carry a
not_after deadline. Rejected orders consume neither order
identifier nor nonce, and accepted state round trips through JSON
so replay, duplicate, and ramp checks survive across batches.

The reference implementation and the alternative integer pipeline
in solution/alt_impl.patch both pass the same behavior suite
offline and under live Compose. The baseline fails the suite in
both modes. Partial implementations missing one guard each are
rejected, and targeted mutants of the reference gate are detected
at the rate recorded in reports/mutation_report.json. Measured
evidence for each claim lives under reports, including the seeded
bench log in reports/bench_run.txt.
