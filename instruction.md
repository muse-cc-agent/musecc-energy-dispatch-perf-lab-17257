# Energy dispatch order gate hardening

The bottleneck profile comes first. A dispatch desk pushes signed
setpoint orders for eight feeders in bursts, and the gate has to
verify each order, apply feeder limits, and write a redacted audit
row without falling behind the burst. The measurable targets are a
seeded bench of 20000 orders finishing inside 5 seconds with peak
resident memory under 128 MB, deterministic output for a fixed seed,
and exact three decimal megawatt arithmetic with no float drift.

The shipped baseline in app/gridguard accepts nearly everything. It
does not verify signatures against the key ring, keeps no replay or
duplicate state, ignores feeder capacity and ramp limits, and writes
the raw operator identifier into audit rows. Harden it so the
behavior suite passes while the public API stays unchanged:
canonical_payload, sign_order, redact_operator, process_orders,
compliance_report, DispatchEngine, and bench.

## Order shape

Each order is a dict with exactly these fields: order_id, feeder_id,
operator_id, operator_role, issued_at, valid_from, valid_until,
setpoint_mw, nonce, key_id, signature. Timestamps are ISO 8601 with
a timezone. setpoint_mw is a decimal string with at most three
decimal places, never a float, never negative. The nonce is at
least eight characters. Anything else is rejected as malformed.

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
dict with material, status, and an optional not_after deadline
that rejects orders whose valid_from is later, allowed_roles, an optional now
timestamp, optional maintenance windows, an optional
curtailment_cap_mw, derating windows with a temporary cap_mw,
feeder_groups with an aggregate cap_mw across member feeders,
max_future_skew_seconds defaulting to 300, and
audit_retention_days defaulting to 2555.

## Gate order

Orders are processed sorted by valid_from then order_id. The first
failing gate fixes the rejection reason, in this priority: malformed,
unknown_feeder, unauthorized_role, unknown_key, retired_key, key_expired,
bad_signature, window_too_long (validity span over four hours),
expired (valid_until at or before config now), issued_late (issued
more than the skew after valid_from), issued_early (issued more
than a day before valid_from), duplicate, duplicate_conflict,
replay_nonce, maintenance_window (valid_from inside a window for
that feeder, end exclusive), curtailment_cap, derating_cap,
capacity_exceeded, group_cap_exceeded, stale_order, ramp_exceeded.

Duplicate means the same order_id with the same signed payload was
already accepted. Duplicate conflict means the order_id was accepted
with a different payload. Replay means the nonce was already
consumed by an accepted order. Rejected orders consume neither
order_id nor nonce. State returned from one batch can be passed to
the next batch, and through JSON, to keep replay, duplicate, and
ramp checks working across batches.

Ramp compares against the last accepted setpoint on the same feeder.
The allowed move is ramp_mw_per_min times the minutes between the
two valid_from timestamps. A move exactly at the bound passes. An
order whose valid_from is earlier than the last accepted setpoint
time on that feeder is stale_order. The first accepted order on a
feeder has no ramp predecessor.

## Outputs

process_orders returns decisions, summary, audit, and state. Each
decision carries order_id, feeder_id, status, reason, setpoint_mw
normalized to three decimals or null, and valid_from normalized or
null. The summary carries total, accepted, rejected, by_reason,
feeder_final_mw, total_final_mw, peak_utilization rounded to six
decimals, audit_retention_days, and redacted_fields. Audit rows
mirror decisions but replace the operator identifier with
redact_operator output, which keeps the first two characters and
the last character around three stars, or three stars alone for
short identifiers. The raw operator identifier must not appear in
audit output. compliance_report derives counts, acceptance ratio,
audit entry count, retention, and redaction fields from a result.

## Bench

bench(records, seed) builds a deterministic synthetic stream across
eight feeders with a seeded random walk inside ramp and capacity
bounds, signs every order, processes the batch, and reports
records, seed, accepted, rejected, seconds, records_per_second,
peak_rss_mb, and a checksum of the decisions. The same seed must
produce the same checksum. Non positive record counts raise
ValueError. All data is synthetic; no real grid, customer, or
operator data appears anywhere in the task.

Feeder groups model a shared substation limit. When a group lists
the order feeder, the projected total replaces that feeder last
accepted setpoint with the new setpoint and adds the last accepted
setpoints of the other member feeders. A projected total above the
group cap is rejected as group_cap_exceeded, and exactly at the cap
passes. Derating windows temporarily lower one feeder ceiling; the
lowest active derating cap binds when it is below nameplate
capacity, with the same boundary rule.
