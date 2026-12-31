import copy
import json
import unittest

from gridguard import (DispatchEngine, canonical_payload, compliance_report,
                       process_orders, redact_operator, sign_order)

MATERIAL = "unit-test-material-17257"


def make_config(**overrides):
    config = {
        "feeders": {
            "F01": {"capacity_mw": "300.000", "ramp_mw_per_min": "10.000"},
            "F02": {"capacity_mw": "120.000", "ramp_mw_per_min": "5.000"},
        },
        "keys": {
            "key-a": MATERIAL,
            "key-old": {"material": "retired-material", "status": "retired"},
        },
        "allowed_roles": ["dispatcher", "admin"],
        "now": "2027-01-01T00:00:00Z",
    }
    config.update(overrides)
    return config


def make_order(**overrides):
    order = {
        "order_id": "ord-1",
        "feeder_id": "F01",
        "operator_id": "operator-jane-42",
        "operator_role": "dispatcher",
        "issued_at": "2027-01-01T00:59:00Z",
        "valid_from": "2027-01-01T01:00:00Z",
        "valid_until": "2027-01-01T02:00:00Z",
        "setpoint_mw": "100.000",
        "nonce": "nonce-0001",
        "key_id": "key-a",
        "signature": "",
    }
    order.update(overrides)
    if "signature" not in overrides:
        order["signature"] = sign_order(order, MATERIAL)
    return order


def reason_of(result, index=0):
    return result["decisions"][index]["reason"]


class SignatureAndIdentityTests(unittest.TestCase):
    def test_valid_order_accepted(self):
        result = process_orders([make_order()], make_config())
        self.assertEqual(result["summary"]["accepted"], 1)
        self.assertEqual(reason_of(result), "accepted")
        self.assertEqual(result["summary"]["feeder_final_mw"], {"F01": "100.000"})
        self.assertEqual(result["summary"]["total_final_mw"], "100.000")
        self.assertAlmostEqual(result["summary"]["peak_utilization"], 0.333333)

    def test_tampered_setpoint_rejected(self):
        order = make_order()
        order["setpoint_mw"] = "101.000"
        result = process_orders([order], make_config())
        self.assertEqual(reason_of(result), "bad_signature")

    def test_wrong_key_material_rejected(self):
        order = make_order(signature=sign_order(make_order(), "other-material"))
        result = process_orders([order], make_config())
        self.assertEqual(reason_of(result), "bad_signature")

    def test_unknown_key_rejected(self):
        result = process_orders([make_order(key_id="key-missing")], make_config())
        self.assertEqual(reason_of(result), "unknown_key")

    def test_retired_key_rejected(self):
        order = make_order(key_id="key-old")
        order["signature"] = sign_order(order, "retired-material")
        result = process_orders([order], make_config())
        self.assertEqual(reason_of(result), "retired_key")

    def test_viewer_role_rejected(self):
        result = process_orders([make_order(operator_role="viewer")], make_config())
        self.assertEqual(reason_of(result), "unauthorized_role")

    def test_admin_role_accepted(self):
        result = process_orders([make_order(operator_role="admin")], make_config())
        self.assertEqual(reason_of(result), "accepted")

    def test_unknown_feeder_rejected(self):
        result = process_orders([make_order(feeder_id="F99")], make_config())
        self.assertEqual(reason_of(result), "unknown_feeder")

    def test_canonical_normalizes_mw_and_offset(self):
        plain = make_order(setpoint_mw="100.5")
        shifted = make_order(setpoint_mw="100.500",
                             valid_from="2027-01-01T03:00:00+02:00",
                             issued_at="2027-01-01T02:59:00+02:00",
                             valid_until="2027-01-01T04:00:00+02:00")
        self.assertEqual(canonical_payload(plain), canonical_payload(shifted))
        self.assertEqual(plain["signature"], shifted["signature"])

    def test_signature_depends_on_key_material(self):
        order = make_order()
        self.assertNotEqual(sign_order(order, MATERIAL),
                            sign_order(order, "different-material"))


class ShapeAndWindowTests(unittest.TestCase):
    def test_missing_field_malformed(self):
        order = make_order()
        del order["nonce"]
        self.assertEqual(reason_of(process_orders([order], make_config())),
                         "malformed")

    def test_extra_field_malformed(self):
        order = make_order()
        order["comment"] = "extra"
        self.assertEqual(reason_of(process_orders([order], make_config())),
                         "malformed")

    def test_short_nonce_malformed(self):
        result = process_orders([make_order(nonce="abc")], make_config())
        self.assertEqual(reason_of(result), "malformed")

    def test_float_setpoint_malformed(self):
        result = process_orders([make_order(setpoint_mw=100.0)], make_config())
        self.assertEqual(reason_of(result), "malformed")

    def test_excess_precision_malformed(self):
        result = process_orders([make_order(setpoint_mw="100.0001")], make_config())
        self.assertEqual(reason_of(result), "malformed")

    def test_negative_setpoint_malformed(self):
        result = process_orders([make_order(setpoint_mw="-1.000")], make_config())
        self.assertEqual(reason_of(result), "malformed")

    def test_naive_timestamp_malformed(self):
        result = process_orders(
            [make_order(valid_from="2027-01-01T01:00:00")], make_config())
        self.assertEqual(reason_of(result), "malformed")

    def test_inverted_window_malformed(self):
        result = process_orders(
            [make_order(valid_until="2027-01-01T00:30:00Z")], make_config())
        self.assertEqual(reason_of(result), "malformed")

    def test_window_too_long(self):
        result = process_orders(
            [make_order(valid_until="2027-01-01T06:00:01Z")], make_config())
        self.assertEqual(reason_of(result), "window_too_long")

    def test_expired_order(self):
        order = make_order(issued_at="2026-12-31T22:59:00Z",
                           valid_from="2026-12-31T23:00:00Z",
                           valid_until="2026-12-31T23:30:00Z")
        self.assertEqual(reason_of(process_orders([order], make_config())),
                         "expired")

    def test_issued_late(self):
        result = process_orders(
            [make_order(issued_at="2027-01-01T01:10:00Z")], make_config())
        self.assertEqual(reason_of(result), "issued_late")

    def test_issued_early(self):
        result = process_orders(
            [make_order(issued_at="2026-12-30T00:00:00Z")], make_config())
        self.assertEqual(reason_of(result), "issued_early")

    def test_zero_setpoint_accepted(self):
        result = process_orders([make_order(setpoint_mw="0.000")], make_config())
        self.assertEqual(reason_of(result), "accepted")
        self.assertEqual(result["summary"]["total_final_mw"], "0.000")


class ReplayAndStateTests(unittest.TestCase):
    def test_exact_duplicate_rejected(self):
        order = make_order()
        result = process_orders([order, copy.deepcopy(order)], make_config())
        self.assertEqual([d["reason"] for d in result["decisions"]],
                         ["accepted", "duplicate"])

    def test_duplicate_conflict_rejected(self):
        first = make_order()
        second = make_order(setpoint_mw="90.000", nonce="nonce-0002")
        result = process_orders([first, second], make_config())
        self.assertEqual(reason_of(result, 1), "duplicate_conflict")

    def test_replayed_nonce_rejected(self):
        first = make_order()
        second = make_order(order_id="ord-2", setpoint_mw="95.000")
        result = process_orders([first, second], make_config())
        self.assertEqual(reason_of(result, 1), "replay_nonce")

    def test_state_resume_blocks_replay_across_batches(self):
        engine = DispatchEngine(make_config())
        first = engine.process([make_order()])
        self.assertEqual(first["summary"]["accepted"], 1)
        state = json.loads(json.dumps(engine.state))
        resumed = DispatchEngine(make_config(), state)
        again = resumed.process([make_order(order_id="ord-9",
                                            setpoint_mw="95.000")])
        self.assertEqual(reason_of(again), "replay_nonce")

    def test_rejected_order_does_not_consume_nonce(self):
        bad = make_order(operator_role="viewer")
        good = make_order(order_id="ord-2")
        result = process_orders([bad, good], make_config())
        self.assertEqual([d["reason"] for d in result["decisions"]],
                         ["unauthorized_role", "accepted"])

    def test_processing_order_is_deterministic(self):
        later = make_order(order_id="ord-late", nonce="nonce-0010",
                           valid_from="2027-01-01T01:30:00Z",
                           valid_until="2027-01-01T02:30:00Z",
                           issued_at="2027-01-01T01:29:00Z",
                           setpoint_mw="105.000")
        earlier = make_order()
        result = process_orders([later, earlier], make_config())
        self.assertEqual([d["order_id"] for d in result["decisions"]],
                         ["ord-1", "ord-late"])
        self.assertEqual(result["summary"]["accepted"], 2)


class FeederLimitTests(unittest.TestCase):
    def test_capacity_exceeded(self):
        result = process_orders([make_order(setpoint_mw="300.001")], make_config())
        self.assertEqual(reason_of(result), "capacity_exceeded")

    def test_capacity_boundary_accepted(self):
        result = process_orders([make_order(setpoint_mw="300.000")], make_config())
        self.assertEqual(reason_of(result), "accepted")
        self.assertEqual(result["summary"]["peak_utilization"], 1.0)

    def test_ramp_exceeded(self):
        first = make_order()
        second = make_order(order_id="ord-2", nonce="nonce-0002",
                            issued_at="2027-01-01T01:00:30Z",
                            valid_from="2027-01-01T01:01:00Z",
                            valid_until="2027-01-01T02:01:00Z",
                            setpoint_mw="111.000")
        result = process_orders([first, second], make_config())
        self.assertEqual(reason_of(result, 1), "ramp_exceeded")

    def test_ramp_boundary_accepted(self):
        first = make_order()
        second = make_order(order_id="ord-2", nonce="nonce-0002",
                            issued_at="2027-01-01T01:00:30Z",
                            valid_from="2027-01-01T01:01:00Z",
                            valid_until="2027-01-01T02:01:00Z",
                            setpoint_mw="110.000")
        result = process_orders([first, second], make_config())
        self.assertEqual(reason_of(result, 1), "accepted")

    def test_stale_order_after_resume(self):
        engine = DispatchEngine(make_config())
        engine.process([make_order()])
        stale = make_order(order_id="ord-0", nonce="nonce-0000",
                           issued_at="2027-01-01T00:29:00Z",
                           valid_from="2027-01-01T00:30:00Z",
                           valid_until="2027-01-01T01:30:00Z",
                           setpoint_mw="100.000")
        self.assertEqual(reason_of(engine.process([stale])), "stale_order")

    def test_maintenance_window(self):
        config = make_config(maintenance=[{
            "feeder_id": "F01",
            "start": "2027-01-01T00:30:00Z",
            "end": "2027-01-01T01:30:00Z",
        }])
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "maintenance_window")

    def test_maintenance_end_is_exclusive(self):
        config = make_config(maintenance=[{
            "feeder_id": "F01",
            "start": "2027-01-01T00:00:00Z",
            "end": "2027-01-01T01:00:00Z",
        }])
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "accepted")

    def test_curtailment_cap(self):
        config = make_config(curtailment_cap_mw="80.000")
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "curtailment_cap")

    def test_curtailment_boundary_accepted(self):
        config = make_config(curtailment_cap_mw="100.000")
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "accepted")

    def test_multi_feeder_totals(self):
        first = make_order()
        second = make_order(order_id="ord-2", feeder_id="F02",
                            nonce="nonce-0002", setpoint_mw="60.000")
        result = process_orders([first, second], make_config())
        self.assertEqual(result["summary"]["feeder_final_mw"],
                         {"F01": "100.000", "F02": "60.000"})
        self.assertEqual(result["summary"]["total_final_mw"], "160.000")
        self.assertAlmostEqual(result["summary"]["peak_utilization"], 0.5)


class AuditAndComplianceTests(unittest.TestCase):
    def test_audit_redacts_operator(self):
        result = process_orders([make_order()], make_config())
        self.assertEqual(result["audit"][0]["operator_redacted"], "op***2")
        self.assertNotIn("operator-jane-42", json.dumps(result["audit"]))
        self.assertEqual(result["summary"]["redacted_fields"], ["operator_id"])

    def test_redact_short_identifier(self):
        self.assertEqual(redact_operator("ab"), "***")
        self.assertEqual(redact_operator(""), "***")

    def test_rejected_orders_still_audited(self):
        result = process_orders([make_order(operator_role="viewer")],
                                make_config())
        self.assertEqual(len(result["audit"]), 1)
        self.assertEqual(result["audit"][0]["reason"], "unauthorized_role")
        self.assertEqual(result["summary"]["by_reason"],
                         {"unauthorized_role": 1})

    def test_compliance_report(self):
        orders = [make_order(),
                  make_order(order_id="ord-2", nonce="nonce-0002",
                             operator_role="viewer")]
        result = process_orders(orders, make_config())
        report = compliance_report(result)
        self.assertEqual(report["total"], 2)
        self.assertEqual(report["accepted"], 1)
        self.assertEqual(report["acceptance_ratio"], 0.5)
        self.assertEqual(report["audit_entries"], 2)
        self.assertEqual(report["audit_retention_days"], 2555)
        self.assertEqual(report["redacted_fields"], ["operator_id"])

    def test_empty_batch(self):
        result = process_orders([], make_config())
        self.assertEqual(result["summary"]["total"], 0)
        self.assertEqual(result["summary"]["total_final_mw"], "0.000")
        self.assertEqual(result["summary"]["peak_utilization"], 0.0)
        self.assertEqual(compliance_report(result)["acceptance_ratio"], 0.0)

    def test_decimal_total_has_no_float_drift(self):
        orders = [
            make_order(setpoint_mw="0.100"),
            make_order(order_id="ord-2", feeder_id="F02", nonce="nonce-0002",
                       setpoint_mw="0.200"),
        ]
        result = process_orders(orders, make_config())
        self.assertEqual(result["summary"]["total_final_mw"], "0.300")




class ConfigVariantTests(unittest.TestCase):
    def test_active_dict_key_accepted(self):
        config = make_config(keys={"key-a": {"material": MATERIAL,
                                             "status": "active"}})
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "accepted")

    def test_custom_skew_allows_later_issue(self):
        config = make_config(max_future_skew_seconds=900)
        result = process_orders(
            [make_order(issued_at="2027-01-01T01:10:00Z")], config)
        self.assertEqual(reason_of(result), "accepted")

    def test_custom_retention_days_flow_through(self):
        config = make_config(audit_retention_days=3650)
        result = process_orders([make_order()], config)
        self.assertEqual(result["summary"]["audit_retention_days"], 3650)
        self.assertEqual(compliance_report(result)["audit_retention_days"],
                         3650)

    def test_maintenance_on_other_feeder_ignored(self):
        config = make_config(maintenance=[{
            "feeder_id": "F02",
            "start": "2027-01-01T00:30:00Z",
            "end": "2027-01-01T01:30:00Z",
        }])
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "accepted")

    def test_curtailment_above_capacity_leaves_capacity_reason(self):
        config = make_config(curtailment_cap_mw="400.000")
        result = process_orders([make_order(setpoint_mw="350.000")], config)
        self.assertEqual(reason_of(result), "capacity_exceeded")

    def test_duplicate_detected_across_state_resume(self):
        engine = DispatchEngine(make_config())
        engine.process([make_order()])
        state = json.loads(json.dumps(engine.state))
        resumed = DispatchEngine(make_config(), state)
        self.assertEqual(reason_of(resumed.process([make_order()])),
                         "duplicate")


class TopologyAndKeyLifetimeTests(unittest.TestCase):
    def test_group_cap_counts_other_feeders(self):
        config = make_config(feeder_groups={
            "north": {"feeders": ["F01", "F02"], "cap_mw": "150.000"}})
        orders = [make_order(),
                  make_order(order_id="ord-2", feeder_id="F02",
                             nonce="nonce-0002", setpoint_mw="60.000")]
        result = process_orders(orders, config)
        self.assertEqual(reason_of(result, 1), "group_cap_exceeded")

    def test_group_cap_boundary_accepted(self):
        config = make_config(feeder_groups={
            "north": {"feeders": ["F01", "F02"], "cap_mw": "160.000"}})
        orders = [make_order(),
                  make_order(order_id="ord-2", feeder_id="F02",
                             nonce="nonce-0002", setpoint_mw="60.000")]
        result = process_orders(orders, config)
        self.assertEqual(result["summary"]["accepted"], 2)

    def test_group_cap_uses_projected_replacement(self):
        config = make_config(feeder_groups={
            "north": {"feeders": ["F01", "F02"], "cap_mw": "150.000"}})
        orders = [make_order(),
                  make_order(order_id="ord-2", nonce="nonce-0002",
                             issued_at="2027-01-01T01:09:00Z",
                             valid_from="2027-01-01T01:10:00Z",
                             valid_until="2027-01-01T02:10:00Z",
                             setpoint_mw="140.000")]
        result = process_orders(orders, config)
        self.assertEqual(reason_of(result, 1), "accepted")

    def test_derating_cap(self):
        config = make_config(derating=[{
            "feeder_id": "F01", "start": "2027-01-01T00:30:00Z",
            "end": "2027-01-01T01:30:00Z", "cap_mw": "80.000"}])
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "derating_cap")

    def test_derating_boundary_accepted(self):
        config = make_config(derating=[{
            "feeder_id": "F01", "start": "2027-01-01T00:30:00Z",
            "end": "2027-01-01T01:30:00Z", "cap_mw": "100.000"}])
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "accepted")

    def test_derating_inactive_outside_window(self):
        config = make_config(derating=[{
            "feeder_id": "F01", "start": "2027-01-01T02:30:00Z",
            "end": "2027-01-01T03:30:00Z", "cap_mw": "80.000"}])
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "accepted")

    def test_key_expired_after_not_after(self):
        config = make_config(keys={"key-a": {
            "material": MATERIAL, "status": "active",
            "not_after": "2027-01-01T00:30:00Z"}})
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "key_expired")

    def test_key_valid_at_not_after_boundary(self):
        config = make_config(keys={"key-a": {
            "material": MATERIAL, "status": "active",
            "not_after": "2027-01-01T01:00:00Z"}})
        result = process_orders([make_order()], config)
        self.assertEqual(reason_of(result), "accepted")


if __name__ == "__main__":
    unittest.main()
