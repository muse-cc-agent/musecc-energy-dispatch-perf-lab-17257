# Energy dispatch order gate hardening

The bottleneck profile comes first. A dispatch desk pushes signed
setpoint orders for eight feeders in bursts, and the gate has to
verify each order, apply feeder limits, persist a redacted audit
row, and answer over HTTP without falling behind the burst. The
measurable targets are a seeded bench of 20000 orders finishing
inside 5 seconds with peak resident memory under 128 MB,
deterministic output for a fixed seed, and exact three decimal
megawatt arithmetic with no float drift.

Harden the gate in app/gridguard so the behavior suite passes while
the public API stays unchanged: canonical_payload, sign_order,
redact_operator, process_orders, compliance_report, DispatchEngine,
and bench. The service layer around the gate is already wired: real
PostgreSQL persistence through the pg8000 driver, real Redis caching
through the redis-py client, and a ThreadingHTTPServer front end.
Keep that wiring intact and make the gate decisions correct, so
library, CLI, and HTTP behavior agree.

## Runtime and infrastructure

Dependencies are pinned in requirements.lock: pg8000 1.31.2 and
redis 5.2.1 plus their transitive pins, all permissive licenses.
The Dockerfile installs that lock file and packages only the app
source, db/init, fixtures, and this instruction file. Compose runs
five services on an internal bridge network. The db service is
postgres:16.4-alpine initialized from the single db/init SQL file
and probed with pg_isready. The cache service is redis:7.2-alpine
probed with redis-cli ping. The api service runs the long lived
serve command, bind mounts the app source read only, waits for db
and cache health, and answers GET /health only when a Postgres
SELECT 1 and a Redis PING both succeed. The solve service mounts
only the app source, db/init, fixtures, instruction.md, and
requirements.lock, with no network. The verify service waits for
db, cache, and api health, mounts the app read only and the test
suite at an independent read only path, and runs the live
integration suite followed by the full suite with PGHOST=db,
REDIS_HOST=cache, API_BASE_URL=http://api:8080, and
REQUIRE_LIVE_INFRA=1. Database and cache clients close in finally
blocks on every operation.

## HTTP contract

GET /health returns status, per backend checks, and live infra
flags. GET /summary returns metrics, stored decision count, table
names, public settings, routes, and recent decision counts.
GET /decisions pages recent decisions with offset and limit query
values. GET /decisions/<order_id> returns one stored decision.
POST /dispatch accepts a JSON object with an orders list and an
optional config object, runs the batch through the gate, persists
decisions to Postgres, caches them in Redis with a TTL, indexes
order identifiers in per feeder sets, and returns decisions,
summary, audit, state, stored, and cached counts. Without a config
in the body the service uses its built in demo config: feeders F01
at 300.000 MW capacity and 10.000 MW per minute ramp, F02 at
120.000 MW and 5.000 MW per minute, key-a with material
gridguard-live-material-17257, roles dispatcher and admin, and a
config clock of 2027-01-01T00:00:00Z.

## Order shape

Each order is a dict with exactly these fields: order_id, feeder_id,
operator_id, operator_role, issued_at, valid_from, valid_until,
setpoint_mw, nonce, key_id, signature. Timestamps are ISO 8601 with
a timezone. setpoint_mw is a decimal string with at most three
decimal places, never a float, never negative. The nonce is at
least eight characters. Text fields are non empty strings. Anything
else is rejected as malformed. In particular an order whose
valid_until is at or before its valid_from, that is
valid_until <= valid_from, is rejected as malformed.

## Signing

The canonical payload joins the signed fields in the order listed
above, excluding signature, with a pipe separator. Timestamps are
normalized to UTC in the form 2027-01-01T01:00:00Z and the setpoint
is normalized to three decimals, so equivalent spellings sign the
same. sign_order is HMAC SHA256 keyed by the key material. A
signature that does not match is rejected as bad_signature.

## Config

Config carries feeders with capacity_mw and ramp_mw_per_min per
feeder, a keys mapping where each entry is either key material or a
dict with material, status, and an optional not_after deadline that
rejects orders whose valid_from is later, allowed_roles, an
optional now timestamp, an optional curtailment_cap_mw,
max_future_skew_seconds defaulting to 300, and
audit_retention_days defaulting to 2555.

Three optional config keys use these exact JSON shapes.
maintenance is a list of window objects, each object having
exactly the keys feeder_id, start, and end, written as
[{"feeder_id": "F01", "start": "2027-01-01T00:30:00Z",
"end": "2027-01-01T01:30:00Z"}]. The start and end values are
ISO 8601 timestamps with a timezone and the window is half open,
so an order whose valid_from equals start is inside the window
and an order whose valid_from equals end is outside it.
derating is a list of window objects, each object having exactly
the keys feeder_id, start, end, and cap_mw, written as
[{"feeder_id": "F01", "start": "2027-01-01T00:30:00Z",
"end": "2027-01-01T01:30:00Z", "cap_mw": "80.000"}]. The cap_mw
value is a decimal string with at most three decimal places, the
window is half open in the same way, and when several derating
windows for one feeder cover valid_from the lowest cap_mw wins.
feeder_groups is an object mapping a group name to a group object
with exactly the keys feeders and cap_mw, written as
{"north": {"feeders": ["F01", "F02"], "cap_mw": "350.000"}}. The
feeders value is a list of feeder_id strings and cap_mw is a
decimal string with at most three decimal places. The projected
group total is the candidate setpoint plus the last accepted
setpoint of every other member feeder, and a projected total
above cap_mw is rejected as group_cap_exceeded while a total
exactly at cap_mw passes.

## Gate order

Orders are processed sorted by valid_from then order_id. The first
failing gate fixes the rejection reason, in this priority:
malformed, unknown_feeder, unauthorized_role, unknown_key,
retired_key, key_expired, bad_signature, window_too_long (validity
span over four hours), expired (valid_until at or before config
now), issued_late (issued more than the skew after valid_from),
issued_early (issued more than a day before valid_from), duplicate,
duplicate_conflict, replay_nonce, maintenance_window (valid_from
inside a window for that feeder, end exclusive), curtailment_cap,
derating_cap, capacity_exceeded, group_cap_exceeded, stale_order,
ramp_exceeded.

Duplicate means the same order_id with the same signed payload was
already accepted. Duplicate conflict means the order_id was accepted
with a different payload. Replay means the nonce was already
consumed by an accepted order. Rejected orders consume neither
order_id nor nonce. State returned from one batch can be passed to
the next batch, and through JSON, to keep replay, duplicate, and
ramp checks working across batches.

Ramp compares against the last accepted setpoint on the same
feeder. The allowed move is ramp_mw_per_min times the minutes
between the two valid_from timestamps. A move exactly at the bound
passes. An order whose valid_from is earlier than the last accepted
setpoint time on that feeder is stale_order. The first accepted
order on a feeder has no ramp predecessor.

Feeder groups model a shared substation limit. When a group lists
the order feeder, the projected total replaces that feeder last
accepted setpoint with the new setpoint and adds the last accepted
setpoints of the other member feeders. A projected total above the
group cap is rejected as group_cap_exceeded, and exactly at the cap
passes. Derating windows temporarily lower one feeder ceiling; the
lowest active derating cap binds when it is below nameplate
capacity, with the same boundary rule. A curtailment cap binds the
same way when below capacity.

## Outputs

process_orders returns decisions, summary, audit, and state. Each
decision carries order_id, feeder_id, status, reason, setpoint_mw
normalized to three decimals or null, and valid_from normalized or
null. The summary carries total, accepted, rejected, by_reason,
feeder_final_mw, total_final_mw, peak_utilization rounded to six
decimals, audit_retention_days, and redacted_fields holding
operator_id. Audit rows mirror decisions but replace the operator
identifier with redact_operator output, which keeps the first two
characters and the last character around three stars, or three
stars alone for short identifiers. The raw operator identifier
must not appear in audit output. compliance_report derives counts,
acceptance ratio, audit entry count, retention, and redaction
fields from a result.

## Bench

bench(records, seed) builds a deterministic synthetic stream across
eight feeders with a seeded random walk inside ramp and capacity
bounds, signs every order, processes the batch, and reports
records, seed, accepted, rejected, seconds, records_per_second,
peak_rss_mb, and a checksum of the decisions. The same seed must
produce the same checksum. Non positive record counts raise
ValueError. All data is synthetic; no real grid, customer, or
operator data appears anywhere in the task.
