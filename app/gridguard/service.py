"""Service wiring: engine callback, store, cache, metrics, health.

This is the composition root. It builds the store and cache from
settings, holds the metrics registry and the resumable gate state,
and exposes the operations the HTTP layer and the CLI share. The
engine is reached through a late bound callback that resolves the
installed engine module attribute at call time, so replacing the
engine implementation changes HTTP and CLI behavior together with
no other wiring change.
"""

import json

from . import engine
from .audit import audit_leaks_operator
from .cache import build_cache
from .checkpoint import checkpoint_document, checkpoint_summary, verify_document
from .config import demo_config, load_settings
from .events import summarize_rows, window_stats
from .health import backend_names, health_line, is_healthy, probe
from .http_service import route_table
from .logging_setup import format_event, get_logger, known_events, log_event
from .metrics import Metrics, acceptance_rate, rejection_share, summary_line, utilization_band
from .pagination import Page, clamp_page, has_next, page_count
from .retry import RetryPolicy, describe_policy, policy_dict
from .serialization import payload_size, pretty_json, read_ndjson
from .state import load_state, public_state
from .store import build_store


class ServiceContext:
    """One service instance: settings, backends, state, metrics."""

    def __init__(self, settings=None, store=None, cache=None,
                 process_orders=None, config=None):
        self.settings = settings or load_settings()
        self.store = store or build_store(self.settings)
        self.cache = cache or build_cache(self.settings)
        self.metrics = Metrics()
        self.logger = get_logger()
        self.config = config or demo_config()
        self._process_orders = process_orders or (
            lambda orders, cfg, state: engine.process_orders(
                orders, cfg, state))
        self._state = None
        self._recent = []
        self._last_summary = None

    def routes(self):
        return route_table()

    def health(self):
        report = probe(self.settings, self.store, self.cache)
        report["healthy"] = is_healthy(report)
        report["backends"] = backend_names(report)
        report["line"] = health_line(report)
        self.metrics.observe_health()
        log_event(self.logger, "health_probe", status=report["status"])
        return report

    def summary(self):
        return {
            "metrics": self.metrics.snapshot(),
            "last_summary": self._last_summary,
            "stored_decisions": self.store.count_decisions(),
            "tables": self.store.table_names(),
            "config": self.settings.public_dict(),
            "routes": self.routes(),
            "recent": summarize_rows(self._recent),
            "checkpoint": checkpoint_document(load_state(self._state)),
            "checkpoint_summary": checkpoint_summary(
                load_state(self._state)),
            "checkpoint_verified": verify_document(
                checkpoint_document(load_state(self._state))),
            "state": public_state(load_state(self._state)),
            "window": window_stats(self._recent),
            "acceptance_rate": acceptance_rate(self._last_summary),
            "rejection_share": rejection_share(self._last_summary),
            "utilization_band": utilization_band(
                (self._last_summary or {}).get("peak_utilization", 0.0)),
            "summary_line": summary_line(self._last_summary),
            "retry_policy": policy_dict(RetryPolicy()),
            "retry_policy_line": describe_policy(RetryPolicy()),
            "known_events": known_events(),
            "summary_payload_bytes": payload_size(self._last_summary),
            "summary_pretty": pretty_json(self._last_summary),
            "recent_pages": page_count(len(self._recent), 50),
            "recent_has_next": has_next(
                clamp_page(Page(), len(self._recent)), len(self._recent)),
            "event_format_sample": format_event("dispatch", {"total": 0}),
        }

    def _persist(self, result):
        stored = self.store.upsert_decisions(result["decisions"],
                                             result["audit"])
        cached = self.cache.put_decisions(
            result["decisions"], self.settings.cache_ttl)
        self.store.record_run(result["summary"])
        self.cache.put_summary(result["summary"], self.settings.cache_ttl)
        return stored, cached

    def dispatch(self, orders, config=None):
        """Run orders through the gate, persist, and return the result."""
        cfg = config or self.config
        result = self._process_orders(orders, cfg, self._state)
        self._state = result["state"]
        stored, cached = self._persist(result)
        self._recent = (self._recent + result["decisions"])[-1000:]
        self._last_summary = result["summary"]
        self.metrics.observe_summary(result["summary"], stored, cached)
        log_event(self.logger, "dispatch",
                  total=result["summary"]["total"],
                  accepted=result["summary"]["accepted"],
                  stored=stored, cached=cached)
        payload = dict(result)
        payload["stored"] = stored
        payload["cached"] = cached
        payload["audit_leaks_operator"] = any(
            audit_leaks_operator(result["audit"],
                                 order.get("operator_id"))
            for order in orders or [] if isinstance(order, dict))
        return payload

    def dispatch_file(self, config_path, orders_path):
        """Dispatch orders read from NDJSON under a JSON config file."""
        with open(config_path, encoding="utf-8") as handle:
            config = json.load(handle)
        return self.dispatch(read_ndjson(orders_path), config)

    def get_decision(self, order_id):
        cached = self.cache.get_decision(order_id)
        if cached:
            try:
                return json.loads(cached)
            except ValueError:
                pass
        return self.store.get_decision(order_id)

    def list_decisions(self, page):
        return page.envelope(list(self._recent))


def build_context(settings=None):
    """Build a service context from environment settings."""
    return ServiceContext(settings=settings)
