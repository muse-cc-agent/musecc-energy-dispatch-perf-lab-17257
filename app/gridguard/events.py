"""Decision stream summaries for the service layer.

The service keeps a bounded window of recent decisions. This
module folds that window into counts by status, reason, and feeder
so the summary route stays cheap and deterministic.
"""

from collections import Counter


def summarize_rows(rows):
    """Return counts by status, reason, and feeder for rows."""
    status = Counter()
    reason = Counter()
    feeder = Counter()
    for row in rows or []:
        status[row.get("status") or "unknown"] += 1
        reason[row.get("reason") or "unknown"] += 1
        feeder[row.get("feeder_id") or "unknown"] += 1
    return {
        "rows": len(rows or []),
        "by_status": {key: status[key] for key in sorted(status)},
        "by_reason": {key: reason[key] for key in sorted(reason)},
        "by_feeder": {key: feeder[key] for key in sorted(feeder)},
    }


def accepted_rows(rows):
    """Return only the accepted rows from a decision window."""
    return [row for row in rows or [] if row.get("status") == "accepted"]


def rejected_rows(rows):
    """Return only the rejected rows from a decision window."""
    return [row for row in rows or [] if row.get("status") == "rejected"]


def feeder_acceptance(rows):
    """Return accepted share per feeder rounded to six places."""
    totals = Counter()
    accepted = Counter()
    for row in rows or []:
        feeder = row.get("feeder_id") or "unknown"
        totals[feeder] += 1
        if row.get("status") == "accepted":
            accepted[feeder] += 1
    return {feeder: round(accepted[feeder] / totals[feeder], 6)
            for feeder in sorted(totals)}


def top_reasons(rows, limit=3):
    """Return the most frequent rejection reasons with counts."""
    counts = Counter(row.get("reason") for row in rows or []
                     if row.get("status") == "rejected")
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"reason": reason, "count": count}
            for reason, count in ranked[:limit]]


def window_stats(rows):
    """Return compact statistics for a recent decision window."""
    rows = list(rows or [])
    accepted = accepted_rows(rows)
    rejected = rejected_rows(rows)
    return {
        "window_rows": len(rows),
        "window_accepted": len(accepted),
        "window_rejected": len(rejected),
        "window_acceptance": round(len(accepted) / len(rows), 6)
        if rows else 0.0,
        "feeders_seen": sorted({row.get("feeder_id") or "unknown"
                                for row in rows}),
        "top_rejection_reasons": top_reasons(rows),
        "feeder_acceptance": feeder_acceptance(rows),
    }
