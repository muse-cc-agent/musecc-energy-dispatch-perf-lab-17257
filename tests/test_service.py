import json
import threading
import unittest
import urllib.request

from gridguard.config import Settings, demo_config
from gridguard.http_service import make_server
from gridguard.pagination import parse_page
from gridguard.service import ServiceContext
from gridguard import sign_order

MATERIAL = "gridguard-live-material-17257"


def make_order(order_id="svc-1", nonce="svc-nonce-1", mw="100.000"):
    order = {"order_id": order_id, "feeder_id": "F01",
             "operator_id": "operator-svc-9", "operator_role": "dispatcher",
             "issued_at": "2027-01-01T00:59:00Z",
             "valid_from": "2027-01-01T01:00:00Z",
             "valid_until": "2027-01-01T02:00:00Z",
             "setpoint_mw": mw, "nonce": nonce, "key_id": "key-a",
             "signature": ""}
    order["signature"] = sign_order(order, MATERIAL)
    return order


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.context = ServiceContext(settings=Settings(),
                                      config=demo_config())

    def test_health_offline_ok(self):
        report = self.context.health()
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["checks"]["postgres"], "ok")
        self.assertEqual(report["checks"]["redis"], "ok")

    def test_dispatch_persists_and_reads_back(self):
        result = self.context.dispatch([make_order()])
        self.assertEqual(result["summary"]["accepted"], 1)
        self.assertEqual(result["stored"], 1)
        self.assertEqual(result["cached"], 1)
        row = self.context.get_decision("svc-1")
        self.assertEqual(row["status"], "accepted")
        self.assertEqual(self.context.store.count_decisions(), 1)
        self.assertEqual(self.context.cache.feeder_members("F01"), ["svc-1"])

    def test_dispatch_rejects_tampered_order(self):
        order = make_order()
        order["setpoint_mw"] = "101.000"
        result = self.context.dispatch([order])
        self.assertEqual(result["decisions"][0]["reason"], "bad_signature")
        self.assertFalse(result["audit_leaks_operator"])

    def test_summary_and_pagination(self):
        self.context.dispatch([make_order()])
        summary = self.context.summary()
        self.assertEqual(summary["stored_decisions"], 1)
        self.assertEqual(summary["recent"]["rows"], 1)
        page = parse_page({"offset": ["0"], "limit": ["10"]})
        envelope = self.context.list_decisions(page)
        self.assertEqual(envelope["total"], 1)
        self.assertEqual(len(envelope["rows"]), 1)

    def test_http_round_trip_on_real_socket(self):
        server = make_server("127.0.0.1", 0, self.context)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = "http://127.0.0.1:%d" % server.server_address[1]
            with urllib.request.urlopen(base + "/health", timeout=5) as resp:
                health = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(health["status"], "ok")
            body = json.dumps({"orders": [make_order("svc-http-1",
                                                     "svc-nonce-http")]}
                              ).encode("utf-8")
            request = urllib.request.Request(
                base + "/dispatch", data=body, method="POST",
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=5) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(payload["summary"]["accepted"], 1)
            with urllib.request.urlopen(
                    base + "/decisions/svc-http-1", timeout=5) as resp:
                row = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(row["order_id"], "svc-http-1")
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
