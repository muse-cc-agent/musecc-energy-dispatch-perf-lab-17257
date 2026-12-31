"""Utilization metrics and a small in process registry.

Peak utilization is the highest feeder loading ratio in a batch,
rounded to six decimals for the summary. The registry counts HTTP
and service operations so the summary route can report activity
without a metrics backend.
"""

import threading

from .gates import feeder_limits
from .mwmath import parse_mw, ratio


def peak_utilization(config, last_setpoint):
    """Return the highest feeder loading ratio rounded to six places."""
    peak = ratio(0, 1)
    for feeder_id in sorted(last_setpoint or {}):
        mw = parse_mw((last_setpoint[feeder_id] or {}).get("mw"))
        limits = feeder_limits(config, feeder_id)
        if mw is None or not limits or limits[0] <= 0:
            continue
        peak = max(peak, ratio(mw, limits[0]))
    return round(float(peak), 6)


def feeder_final_mw(last_setpoint):
    """Return final setpoint spelling per feeder, sorted by feeder."""
    final = {}
    for feeder_id in sorted(last_setpoint or {}):
        mw = parse_mw((last_setpoint[feeder_id] or {}).get("mw"))
        if mw is not None:
            from .mwmath import format_mw
            final[feeder_id] = format_mw(mw)
    return final


def total_final_mw(last_setpoint):
    """Return the summed final setpoint across feeders as Decimal."""
    from .mwmath import ZERO_MW
    total = ZERO_MW
    for feeder_id in sorted(last_setpoint or {}):
        mw = parse_mw((last_setpoint[feeder_id] or {}).get("mw"))
        if mw is not None:
            total += mw
    return total


class Metrics:
    """Thread safe counters for service operations."""

    def __init__(self):
        self._lock = threading.Lock()
        self._counters = {"batches": 0, "accepted": 0, "rejected": 0,
                          "health_probes": 0, "stored": 0, "cached": 0}

    def observe_summary(self, summary, stored=0, cached=0):
        with self._lock:
            self._counters["batches"] += 1
            self._counters["accepted"] += int(summary.get("accepted", 0))
            self._counters["rejected"] += int(summary.get("rejected", 0))
            self._counters["stored"] += int(stored)
            self._counters["cached"] += int(cached)

    def observe_health(self):
        with self._lock:
            self._counters["health_probes"] += 1

    def snapshot(self):
        with self._lock:
            return dict(self._counters)


def acceptance_rate(summary):
    """Return accepted share of a batch summary rounded to six places."""
    total = int((summary or {}).get("total", 0))
    if not total:
        return 0.0
    return round(int(summary.get("accepted", 0)) / total, 6)


def rejection_share(summary):
    """Return rejected share of a batch summary rounded to six places."""
    total = int((summary or {}).get("total", 0))
    if not total:
        return 0.0
    return round(int(summary.get("rejected", 0)) / total, 6)


def utilization_band(peak):
    """Classify a peak utilization ratio into an operator band."""
    if peak >= 0.95:
        return "saturated"
    if peak >= 0.75:
        return "loaded"
    if peak >= 0.4:
        return "moderate"
    return "light"


def summary_line(summary):
    """Return a one line operator summary of a batch."""
    summary = summary or {}
    return ("total=%d accepted=%d rejected=%d peak=%.6f band=%s"
            % (summary.get("total", 0), summary.get("accepted", 0),
               summary.get("rejected", 0),
               summary.get("peak_utilization", 0.0),
               utilization_band(summary.get("peak_utilization", 0.0))))
