"""Reason codes and error types for the dispatch gate.

Every decision the gate emits carries one reason string. Keeping the
vocabulary in one module lets the engine, the audit writer, the HTTP
layer, and the compliance summary agree on spelling without passing
bare literals around. The codes are stable wire values: clients and
stored audit rows depend on them, so they change only with a version
bump of the whole task.
"""

ACCEPTED = "accepted"
MALFORMED = "malformed"
UNKNOWN_FEEDER = "unknown_feeder"
UNAUTHORIZED_ROLE = "unauthorized_role"
UNKNOWN_KEY = "unknown_key"
RETIRED_KEY = "retired_key"
KEY_EXPIRED = "key_expired"
BAD_SIGNATURE = "bad_signature"
WINDOW_TOO_LONG = "window_too_long"
EXPIRED = "expired"
ISSUED_LATE = "issued_late"
ISSUED_EARLY = "issued_early"
DUPLICATE = "duplicate"
DUPLICATE_CONFLICT = "duplicate_conflict"
REPLAY_NONCE = "replay_nonce"
MAINTENANCE_WINDOW = "maintenance_window"
CURTAILMENT_CAP = "curtailment_cap"
DERATING_CAP = "derating_cap"
CAPACITY_EXCEEDED = "capacity_exceeded"
GROUP_CAP_EXCEEDED = "group_cap_exceeded"
STALE_ORDER = "stale_order"
RAMP_EXCEEDED = "ramp_exceeded"

REJECTION_REASONS = (
    MALFORMED, UNKNOWN_FEEDER, UNAUTHORIZED_ROLE, UNKNOWN_KEY,
    RETIRED_KEY, KEY_EXPIRED, BAD_SIGNATURE, WINDOW_TOO_LONG, EXPIRED,
    ISSUED_LATE, ISSUED_EARLY, DUPLICATE, DUPLICATE_CONFLICT,
    REPLAY_NONCE, MAINTENANCE_WINDOW, CURTAILMENT_CAP, DERATING_CAP,
    CAPACITY_EXCEEDED, GROUP_CAP_EXCEEDED, STALE_ORDER, RAMP_EXCEEDED,
)

ALL_REASONS = (ACCEPTED,) + REJECTION_REASONS


class GateError(Exception):
    """Base class for errors raised by gate infrastructure."""


class StoreError(GateError):
    """Raised when the relational store cannot complete an operation."""


class CacheError(GateError):
    """Raised when the cache layer cannot complete an operation."""


class ConfigError(GateError):
    """Raised when service settings are inconsistent."""


def is_rejection(reason):
    """Return True when a reason code marks a rejected order."""
    return reason in REJECTION_REASONS


def reason_rank(reason):
    """Return the gate priority rank of a reason, lower binds first."""
    if reason == ACCEPTED:
        return len(ALL_REASONS)
    try:
        return REJECTION_REASONS.index(reason)
    except ValueError:
        return len(ALL_REASONS)


def describe_reason(reason):
    """Return a short operator facing sentence for a reason code."""
    table = {
        ACCEPTED: "order accepted and setpoint applied",
        MALFORMED: "order shape or field values are not well formed",
        UNKNOWN_FEEDER: "feeder is not present in the dispatch config",
        UNAUTHORIZED_ROLE: "operator role may not dispatch setpoints",
        UNKNOWN_KEY: "signing key identifier is not in the key ring",
        RETIRED_KEY: "signing key has been retired from service",
        KEY_EXPIRED: "signing key deadline passed before validity",
        BAD_SIGNATURE: "signature does not match the signed payload",
        WINDOW_TOO_LONG: "validity window spans more than four hours",
        EXPIRED: "validity ended at or before the config clock",
        ISSUED_LATE: "order was issued after its validity start",
        ISSUED_EARLY: "order was issued too far ahead of validity",
        DUPLICATE: "same order was already accepted earlier",
        DUPLICATE_CONFLICT: "order identifier was accepted with other data",
        REPLAY_NONCE: "nonce was already consumed by an accepted order",
        MAINTENANCE_WINDOW: "feeder is inside a maintenance window",
        CURTAILMENT_CAP: "setpoint sits above the curtailment ceiling",
        DERATING_CAP: "setpoint sits above the active derating ceiling",
        CAPACITY_EXCEEDED: "setpoint sits above feeder capacity",
        GROUP_CAP_EXCEEDED: "projected feeder group total above its cap",
        STALE_ORDER: "validity starts before the last accepted setpoint",
        RAMP_EXCEEDED: "setpoint move is faster than the ramp limit",
    }
    return table.get(reason, "unrecognized reason code")
