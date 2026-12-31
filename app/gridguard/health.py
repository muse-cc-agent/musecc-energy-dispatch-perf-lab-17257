"""Health probe over store and cache.

The probe performs a real round trip on each configured backend:
SELECT 1 against Postgres and PING against Redis. When live
infrastructure is required but not configured, the report says so
instead of claiming health on fallbacks.
"""


def probe(settings, store, cache):
    """Return the health report mapping for the summary routes."""
    checks = {}
    try:
        checks["postgres"] = "ok" if store.ping() else "down"
    except Exception as exc:
        checks["postgres"] = "error:" + type(exc).__name__
    try:
        checks["redis"] = "ok" if cache.ping() else "down"
    except Exception as exc:
        checks["redis"] = "error:" + type(exc).__name__
    live = settings.live_store and settings.live_cache
    if settings.require_live_infra and not live:
        status = "degraded"
    elif all(value == "ok" for value in checks.values()):
        status = "ok"
    else:
        status = "degraded"
    return {"status": status, "checks": checks,
            "live_infra": bool(live),
            "require_live_infra": bool(settings.require_live_infra)}


def is_healthy(report):
    """Return True when a probe report claims full health."""
    return (report or {}).get("status") == "ok"


def backend_names(report):
    """Return sorted backend names present in a probe report."""
    return sorted((report or {}).get("checks") or {})


def degraded_backends(report):
    """Return backend names whose probe did not report ok."""
    checks = (report or {}).get("checks") or {}
    return [name for name in sorted(checks) if checks[name] != "ok"]


def health_line(report):
    """Return a one line operator spelling of a probe report."""
    report = report or {}
    degraded = degraded_backends(report)
    suffix = " degraded=" + ",".join(degraded) if degraded else ""
    return "status=%s live=%s%s" % (report.get("status", "unknown"),
                                    report.get("live_infra", False),
                                    suffix)
