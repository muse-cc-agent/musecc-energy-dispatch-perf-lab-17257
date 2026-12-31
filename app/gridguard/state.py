"""Resumable gate state.

Accepted orders leave three traces: consumed nonces, order
fingerprints, and the last setpoint per feeder. The state document
is plain JSON data so a batch can stop, persist, and resume with
the same replay and ramp memory.
"""

from .mwmath import format_mw
from .timeutil import format_ts


def empty_state():
    """Return a fresh internal state mapping."""
    return {"seen_nonces": set(), "seen_orders": {}, "last_setpoint": {}}


def load_state(state):
    """Return internal state built from a public state document."""
    return empty_state()


def public_state(state):
    """Return the JSON friendly spelling of internal state."""
    return {
        "seen_nonces": sorted(state.get("seen_nonces") or []),
        "seen_orders": {key: state["seen_orders"][key]
                        for key in sorted(state.get("seen_orders") or {})},
        "last_setpoint": {key: dict(state["last_setpoint"][key])
                          for key in sorted(state.get("last_setpoint")
                                            or {})},
    }


def record_accepted(state, order, fingerprint, setpoint, valid_from):
    """Fold one accepted order into the internal state."""
    state["seen_nonces"].add(order["nonce"])
    state["seen_orders"][order["order_id"]] = fingerprint
    state["last_setpoint"][order["feeder_id"]] = {
        "mw": format_mw(setpoint),
        "at": format_ts(valid_from),
    }
    return state


def last_setpoint(state, feeder_id):
    """Return the last accepted setpoint entry for a feeder."""
    return (state.get("last_setpoint") or {}).get(feeder_id)
