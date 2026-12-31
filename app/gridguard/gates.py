"""Feeder limits, windows, caps, and key ring lookups.

The config describes each feeder with a capacity and a ramp rate,
plus optional maintenance windows, derating windows, a curtailment
ceiling, and feeder groups with aggregate caps. This module reads
that policy document and answers narrow questions about it.
"""

from .config import normalize_config
from .errors import KEY_EXPIRED, RETIRED_KEY, UNKNOWN_KEY
from .mwmath import parse_mw
from .timeutil import in_window, parse_ts


def feeder_limits(config, feeder_id):
    """Return capacity and ramp Decimals for a feeder, or None."""
    feeder = (normalize_config(config).get("feeders") or {}).get(feeder_id)
    if not isinstance(feeder, dict):
        return None
    capacity = parse_mw(feeder.get("capacity_mw"))
    ramp = parse_mw(feeder.get("ramp_mw_per_min"))
    if capacity is None or ramp is None:
        return None
    return capacity, ramp


def known_feeder(config, feeder_id):
    """Return True when the feeder exists with usable limits."""
    return feeder_limits(config, feeder_id) is not None


def key_material(config, key_id, moment=None):
    """Return key material and a reason code for a key identifier.

    Plain string entries are active material. Dict entries carry
    material, a status, and an optional not_after deadline compared
    against the order validity start.
    """
    entry = (normalize_config(config).get("keys") or {}).get(key_id)
    if entry is None:
        return None, UNKNOWN_KEY
    if isinstance(entry, str):
        return entry, None
    if isinstance(entry, dict):
        if entry.get("status", "active") != "active":
            return None, RETIRED_KEY
        material = entry.get("material")
        if not isinstance(material, str) or not material:
            return None, UNKNOWN_KEY
        if entry.get("not_after") is not None:
            deadline = parse_ts(entry.get("not_after"))
            if deadline is None:
                return None, UNKNOWN_KEY
            if moment is not None and moment > deadline:
                return None, KEY_EXPIRED
        return material, None
    return None, UNKNOWN_KEY


def in_maintenance(config, feeder_id, moment):
    """Return True when a maintenance window covers the moment."""
    for window in normalize_config(config).get("maintenance") or []:
        if not isinstance(window, dict):
            continue
        if window.get("feeder_id") != feeder_id:
            continue
        if in_window(moment, parse_ts(window.get("start")),
                     parse_ts(window.get("end"))):
            return True
    return False


def derating_cap(config, feeder_id, moment):
    """Return the lowest active derating cap for a feeder, or None."""
    caps = []
    for window in normalize_config(config).get("derating") or []:
        if not isinstance(window, dict):
            continue
        if window.get("feeder_id") != feeder_id:
            continue
        cap = parse_mw(window.get("cap_mw"))
        if cap is None:
            continue
        if in_window(moment, parse_ts(window.get("start")),
                     parse_ts(window.get("end"))):
            caps.append(cap)
    return min(caps) if caps else None


def curtailment_cap(config):
    """Return the global curtailment ceiling, or None."""
    raw = normalize_config(config).get("curtailment_cap_mw")
    return parse_mw(raw) if raw is not None else None


def group_projected(config, last_setpoint, feeder_id, setpoint):
    """Return projected group totals that include this feeder."""
    projected = []
    groups = normalize_config(config).get("feeder_groups") or {}
    for name in sorted(groups):
        group = groups[name]
        if not isinstance(group, dict):
            continue
        members = group.get("feeders") or []
        if feeder_id not in members:
            continue
        cap = parse_mw(group.get("cap_mw"))
        if cap is None:
            continue
        total = setpoint
        for member in members:
            if member == feeder_id:
                continue
            last = (last_setpoint or {}).get(member)
            if last is not None:
                mw = parse_mw(last.get("mw"))
                if mw is not None:
                    total += mw
        projected.append((name, total, cap))
    return projected
