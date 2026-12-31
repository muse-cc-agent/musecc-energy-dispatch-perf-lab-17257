import json
import os
import unittest
import urllib.request
import uuid

from gridguard import sign_order

MATERIAL = "gridguard-live-material-17257"


def live_required():
    return os.environ.get("REQUIRE_LIVE_INFRA") == "1"


def live_configured():
    return bool(os.environ.get("PGHOST")) and bool(
        os.environ.get("REDIS_HOST"))


def pg_connect():
    import pg8000.dbapi

    return pg8000.dbapi.connect(
        host=os.environ["PGHOST"],
        port=int(os.environ.get("PGPORT", "5432")),
        database=os.environ.get("PGDATABASE", "gridguard"),
        user=os.environ.get("PGUSER", "gridguard"),
        password=os.environ.get("PGPASSWORD", "gridguard-local"))


def redis_client():
    import redis

    return redis.Redis(host=os.environ["REDIS_HOST"],
                       port=int(os.environ.get("REDIS_PORT", "6379")),
                       db=0, decode_responses=True,
                       socket_connect_timeout=3, socket_timeout=5)


def http_json(method, path, body=None):
    base = os.environ.get("API_BASE_URL", "http://api:8080").rstrip("/")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        base + path, data=data, method=method,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as resp:
        return resp.status, json.loads(resp.read().decode("utf-8"))


def make_order(suffix, label, mw="100.000", role="dispatcher"):
    order = {"order_id": "live-%s-%s" % (label, suffix),
             "feeder_id": "F01", "operator_id": "operator-live-42",
             "operator_role": role,
             "issued_at": "2027-01-01T00:59:00Z",
             "valid_from": "2027-01-01T01:00:00Z",
             "valid_until": "2027-01-01T02:00:00Z",
             "setpoint_mw": mw, "nonce": "live-nonce-%s-%s" % (label, suffix),
             "key_id": "key-a", "signature": ""}
    order["signature"] = sign_order(order, MATERIAL)
    return order


class LiveIntegrationTests(unittest.TestCase):
    def setUp(self):
        if live_required() and not live_configured():
            self.fail("REQUIRE_LIVE_INFRA=1 but PGHOST or REDIS_HOST unset")
        if not live_configured():
            self.skipTest("live infra not configured")
        self.suffix = uuid.uuid4().hex[:12]

    def test_native_live_writes_then_business_values(self):
        # Native writes first, so even a failing gate leaves real
        # Postgres rows and Redis command evidence behind.
        conn = pg_connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute("SELECT 1")
                self.assertEqual(cursor.fetchone()[0], 1)
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS live_probe_17257 "
                    "(probe_id TEXT PRIMARY KEY, note TEXT NOT NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now())")
                cursor.execute(
                    "INSERT INTO live_probe_17257 (probe_id, note) "
                    "VALUES (%s, %s) ON CONFLICT (probe_id) DO NOTHING",
                    ("probe-" + self.suffix, "native live write"))
                conn.commit()
                cursor.execute("SELECT count(*) FROM live_probe_17257")
                self.assertGreaterEqual(cursor.fetchone()[0], 1)
                cursor.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'public'")
                tables = {row[0] for row in cursor.fetchall()}
                self.assertIn("dispatch_decisions", tables)
                self.assertIn("dispatch_runs", tables)
                cursor.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'dispatch_decisions'")
                columns = {row[0] for row in cursor.fetchall()}
                for name in ("order_id", "feeder_id", "status", "reason",
                             "setpoint_mw", "operator_redacted", "payload"):
                    self.assertIn(name, columns)
            finally:
                cursor.close()
        finally:
            conn.close()

        client = redis_client()
        try:
            before = client.info("stats")["total_commands_processed"]
            self.assertTrue(client.ping())
            probe_key = "gridguard:live-probe:" + self.suffix
            self.assertTrue(client.setex(probe_key, 300, "probe-value"))
            self.assertEqual(client.get(probe_key), "probe-value")
            ttl = client.ttl(probe_key)
            self.assertGreater(ttl, 0)
            self.assertLessEqual(ttl, 300)
            client.sadd("gridguard:live-probe-set", self.suffix)
            self.assertIn(self.suffix,
                          client.smembers("gridguard:live-probe-set"))
            self.assertEqual(client.delete(probe_key), 1)
            after = client.info("stats")["total_commands_processed"]
            self.assertGreater(after, before)
        finally:
            client.close()

        status, health = http_json("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["checks"]["postgres"], "ok")
        self.assertEqual(health["checks"]["redis"], "ok")
        self.assertTrue(health["live_infra"])

        valid = make_order(self.suffix, "valid")
        tampered = make_order(self.suffix, "tampered")
        tampered["setpoint_mw"] = "101.000"
        viewer = make_order(self.suffix, "viewer", role="viewer")
        status, payload = http_json(
            "POST", "/dispatch", {"orders": [valid, tampered, viewer]})
        self.assertEqual(status, 200)
        reasons = {row["order_id"]: row["reason"]
                   for row in payload["decisions"]}
        self.assertEqual(reasons[valid["order_id"]], "accepted")
        self.assertEqual(reasons[tampered["order_id"]], "bad_signature")
        self.assertEqual(reasons[viewer["order_id"]], "unauthorized_role")
        self.assertEqual(payload["summary"]["accepted"], 1)
        self.assertEqual(payload["summary"]["rejected"], 2)
        self.assertNotIn("operator-live-42", json.dumps(payload["audit"]))
        self.assertEqual(payload["audit"][0]["operator_redacted"], "op***2")
        self.assertGreaterEqual(payload["stored"], 3)
        self.assertGreaterEqual(payload["cached"], 3)

        status, row = http_json("GET", "/decisions/" + valid["order_id"])
        self.assertEqual(status, 200)
        self.assertEqual(row["status"], "accepted")

        conn = pg_connect()
        try:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "SELECT status, reason, operator_redacted "
                    "FROM dispatch_decisions WHERE order_id = %s",
                    (valid["order_id"],))
                stored = cursor.fetchone()
                self.assertIsNotNone(stored)
                self.assertEqual(stored[0], "accepted")
                self.assertEqual(stored[1], "accepted")
                self.assertEqual(stored[2], "op***2")
                cursor.execute("SELECT count(*) FROM dispatch_runs")
                self.assertGreaterEqual(cursor.fetchone()[0], 1)
            finally:
                cursor.close()
        finally:
            conn.close()

        client = redis_client()
        try:
            cached = client.get("gridguard:decision:" + valid["order_id"])
            self.assertIsNotNone(cached)
            self.assertEqual(json.loads(cached)["status"], "accepted")
            self.assertGreater(
                client.ttl("gridguard:decision:" + valid["order_id"]), 0)
            self.assertIn(valid["order_id"],
                          client.smembers("gridguard:feeder:F01"))
            summary = client.get("gridguard:last_summary")
            self.assertIsNotNone(summary)
        finally:
            client.close()


if __name__ == "__main__":
    unittest.main()
