import json
import unittest
from pathlib import Path

from gridguard import process_orders, sign_order

ROOT = Path(__file__).resolve().parents[1]


class AntiCheatTests(unittest.TestCase):
    def test_engine_has_no_network_or_suite_access(self):
        source = (ROOT / "app" / "gridguard" / "engine.py").read_text(
            encoding="utf-8")
        for marker in ("socket", "urllib", "requests", "/tests",
                       "test_dispatch", "ord-1", "operator-jane"):
            self.assertNotIn(marker, source)

    def test_decisions_depend_on_signature_not_order_id(self):
        config = {"feeders": {"F01": {"capacity_mw": "300.000",
                                      "ramp_mw_per_min": "10.000"}},
                  "keys": {"key-a": "audit-material"},
                  "allowed_roles": ["dispatcher"]}
        order = {"order_id": "fresh-id-999", "feeder_id": "F01",
                 "operator_id": "operator-x1", "operator_role": "dispatcher",
                 "issued_at": "2027-01-01T00:59:00Z",
                 "valid_from": "2027-01-01T01:00:00Z",
                 "valid_until": "2027-01-01T02:00:00Z",
                 "setpoint_mw": "50.000", "nonce": "nonce-fresh-1",
                 "key_id": "key-a", "signature": ""}
        order["signature"] = sign_order(order, "audit-material")
        accepted = process_orders([order], config)
        self.assertEqual(accepted["decisions"][0]["status"], "accepted")
        tampered = dict(order, setpoint_mw="51.000")
        rejected = process_orders([tampered], config)
        self.assertEqual(rejected["decisions"][0]["reason"], "bad_signature")
        self.assertNotIn("operator-x1", json.dumps(rejected["audit"]))


if __name__ == "__main__":
    unittest.main()
