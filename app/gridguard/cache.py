"""Cache layer for dispatch decisions and run summaries.

When REDIS_HOST is configured this uses the redis-py client over
TCP: ping for health, setex for decision payloads with a bounded
TTL, get for read through, delete for invalidation, and sadd for
the per feeder index sets. Clients close in finally blocks.
Without a host it falls back to a small in process map with the
same interface, used only by offline tests and the bench.
"""

import time

from .errors import CacheError
from .retry import RetryPolicy, call_with_retry
from .serialization import dumps_canonical

DECISION_PREFIX = "gridguard:decision:"
SUMMARY_KEY = "gridguard:last_summary"
FEEDER_PREFIX = "gridguard:feeder:"


def decision_key(order_id):
    return DECISION_PREFIX + str(order_id)


def feeder_key(feeder_id):
    return FEEDER_PREFIX + str(feeder_id)


class RedisCache:
    """Live cache backed by redis.Redis connections."""

    def __init__(self, settings):
        self._settings = settings

    def _client(self):
        import redis

        s = self._settings
        client = redis.Redis(host=s.redis_host, port=s.redis_port,
                             db=s.redis_db, decode_responses=True,
                             socket_connect_timeout=2, socket_timeout=5)
        call_with_retry(client.ping, RetryPolicy(attempts=5,
                                                 base_delay_s=0.2))
        return client

    def ping(self):
        client = self._client()
        try:
            return bool(client.ping())
        finally:
            client.close()

    def put_decisions(self, rows, ttl):
        if not rows:
            return 0
        client = self._client()
        try:
            pipe = client.pipeline()
            for row in rows:
                pipe.setex(decision_key(row.get("order_id")), ttl,
                           dumps_canonical(row))
                pipe.sadd(feeder_key(row.get("feeder_id")),
                          row.get("order_id"))
            pipe.execute()
            return len(rows)
        except Exception as exc:
            raise CacheError(str(exc))
        finally:
            client.close()

    def put_summary(self, summary, ttl):
        client = self._client()
        try:
            client.setex(SUMMARY_KEY, ttl, dumps_canonical(summary))
            return True
        except Exception as exc:
            raise CacheError(str(exc))
        finally:
            client.close()

    def get_decision(self, order_id):
        client = self._client()
        try:
            return client.get(decision_key(order_id))
        finally:
            client.close()

    def get_summary(self):
        client = self._client()
        try:
            return client.get(SUMMARY_KEY)
        finally:
            client.close()

    def delete_decision(self, order_id):
        client = self._client()
        try:
            return int(client.delete(decision_key(order_id)))
        finally:
            client.close()

    def feeder_members(self, feeder_id):
        client = self._client()
        try:
            return sorted(client.smembers(feeder_key(feeder_id)))
        finally:
            client.close()


class MemoryCache:
    """In process cache with the live interface, offline only."""

    def __init__(self):
        self._values = {}
        self._sets = {}

    def ping(self):
        return True

    def put_decisions(self, rows, ttl):
        expiry = time.time() + ttl
        for row in rows or []:
            self._values[decision_key(row.get("order_id"))] = (
                dumps_canonical(row), expiry)
            self._sets.setdefault(feeder_key(row.get("feeder_id")),
                                  set()).add(row.get("order_id"))
        return len(rows or [])

    def put_summary(self, summary, ttl):
        self._values[SUMMARY_KEY] = (dumps_canonical(summary),
                                     time.time() + ttl)
        return True

    def _get(self, key):
        entry = self._values.get(key)
        if entry is None:
            return None
        value, expiry = entry
        if expiry < time.time():
            del self._values[key]
            return None
        return value

    def get_decision(self, order_id):
        return self._get(decision_key(order_id))

    def get_summary(self):
        return self._get(SUMMARY_KEY)

    def delete_decision(self, order_id):
        return 1 if self._values.pop(decision_key(order_id), None) else 0

    def feeder_members(self, feeder_id):
        return sorted(self._sets.get(feeder_key(feeder_id), set()))


def build_cache(settings):
    """Return the live cache when a host is set, else the fallback."""
    if settings.live_cache:
        return RedisCache(settings)
    return MemoryCache()
