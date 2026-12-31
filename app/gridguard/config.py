"""Dispatch config and service settings.

Two kinds of configuration meet here. The dispatch config is the
per batch policy document: feeders, key ring, allowed roles, clock,
windows, and caps. Service settings come from the environment and
say where Postgres, Redis, and the HTTP listener live. Keeping both
shapes explicit keeps the engine pure and the wiring testable.
"""

import os
from dataclasses import dataclass

DEFAULT_SKEW_SECONDS = 300
DEFAULT_RETENTION_DAYS = 2555
MAX_WINDOW_SECONDS = 14400
MAX_ISSUED_EARLY_SECONDS = 86400
DEMO_KEY_MATERIAL = "gridguard-live-material-17257"


def demo_config():
    """Return the built in config the HTTP service dispatches with."""
    return {
        "feeders": {
            "F01": {"capacity_mw": "300.000", "ramp_mw_per_min": "10.000"},
            "F02": {"capacity_mw": "120.000", "ramp_mw_per_min": "5.000"},
        },
        "keys": {"key-a": DEMO_KEY_MATERIAL},
        "allowed_roles": ["dispatcher", "admin"],
        "now": "2027-01-01T00:00:00Z",
        "audit_retention_days": DEFAULT_RETENTION_DAYS,
    }


def normalize_config(config):
    """Return a dispatch config with defaults filled in."""
    cfg = dict(config or {})
    cfg.setdefault("feeders", {})
    cfg.setdefault("keys", {})
    cfg.setdefault("allowed_roles", ["dispatcher", "admin"])
    cfg.setdefault("maintenance", [])
    cfg.setdefault("derating", [])
    cfg.setdefault("feeder_groups", {})
    cfg.setdefault("max_future_skew_seconds", DEFAULT_SKEW_SECONDS)
    cfg.setdefault("audit_retention_days", DEFAULT_RETENTION_DAYS)
    return cfg


def allowed_roles(config):
    """Return the set of roles permitted to dispatch."""
    return set(normalize_config(config).get("allowed_roles") or [])


def retention_days(config):
    """Return the audit retention horizon in days."""
    try:
        return int(normalize_config(config)["audit_retention_days"])
    except (TypeError, ValueError):
        return DEFAULT_RETENTION_DAYS


def skew_seconds(config):
    """Return the issued after valid_from tolerance in seconds."""
    try:
        return int(normalize_config(config)["max_future_skew_seconds"])
    except (TypeError, ValueError):
        return DEFAULT_SKEW_SECONDS


@dataclass
class Settings:
    """Environment driven wiring for store, cache, and HTTP."""

    pg_host: str = ""
    pg_port: int = 5432
    pg_database: str = "gridguard"
    pg_user: str = "gridguard"
    pg_password: str = "gridguard-local"
    redis_host: str = ""
    redis_port: int = 6379
    redis_db: int = 0
    api_host: str = "0.0.0.0"
    api_port: int = 8080
    cache_ttl: int = 3600
    require_live_infra: bool = False

    @property
    def live_store(self):
        return bool(self.pg_host)

    @property
    def live_cache(self):
        return bool(self.redis_host)

    def public_dict(self):
        """Return settings safe to show on the summary route."""
        return {
            "pg_host": self.pg_host or None,
            "pg_database": self.pg_database,
            "redis_host": self.redis_host or None,
            "api_host": self.api_host,
            "api_port": self.api_port,
            "cache_ttl": self.cache_ttl,
            "require_live_infra": self.require_live_infra,
        }


def _int_env(env, name, fallback):
    try:
        return int(env.get(name, fallback))
    except (TypeError, ValueError):
        return fallback


def load_settings(env=None):
    """Build Settings from an environment mapping."""
    env = os.environ if env is None else env
    return Settings(
        pg_host=env.get("PGHOST", ""),
        pg_port=_int_env(env, "PGPORT", 5432),
        pg_database=env.get("PGDATABASE", "gridguard"),
        pg_user=env.get("PGUSER", "gridguard"),
        pg_password=env.get("PGPASSWORD", "gridguard-local"),
        redis_host=env.get("REDIS_HOST", ""),
        redis_port=_int_env(env, "REDIS_PORT", 6379),
        redis_db=_int_env(env, "REDIS_DB", 0),
        api_host=env.get("API_HOST", "0.0.0.0"),
        api_port=_int_env(env, "API_PORT", 8080),
        cache_ttl=_int_env(env, "CACHE_TTL_SECONDS", 3600),
        require_live_infra=env.get("REQUIRE_LIVE_INFRA", "") == "1",
    )
