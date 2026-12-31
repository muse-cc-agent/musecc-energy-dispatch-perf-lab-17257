"""Feeder limits, windows, caps, and key ring lookups.

The config describes each feeder with a capacity and a ramp rate,
plus optional maintenance windows, derating windows, a curtailment
ceiling, and feeder groups with aggregate caps. This module reads
that policy document and answers narrow questions about it.
"""

from .config import normalize_config
from .mwmath import parse_mw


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


