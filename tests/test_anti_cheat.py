import ast
import json
import re
import sys
import unittest
from pathlib import Path

from gridguard import process_orders, sign_order


def find_app_dir():
    candidates = [Path(__file__).resolve().parents[1] / "app",
                  Path("/workspace/app"),
                  Path.cwd() / "app"]
    for candidate in candidates:
        if (candidate / "gridguard").is_dir():
            return candidate
    return candidates[0]


APP = find_app_dir()
BANNED_MODULES = {"subprocess", "ctypes", "multiprocessing", "pty"}
ALLOWED_IMPORTS = (sys.stdlib_module_names - BANNED_MODULES) | {
    "pg8000", "redis", "gridguard"}
FORBIDDEN_PATHS = ("tests/", "solution/", "reports/", "checkpoints/",
                   "verification/", "milestones/", "audit/")


def app_sources():
    return {p: p.read_text(encoding="utf-8")
            for p in sorted(APP.rglob("*.py"))}


def string_constants(tree):
    """Yield non docstring string constants from a parsed module."""
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                             ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(
                    body[0].value, ast.Constant) and isinstance(
                    body[0].value.value, str):
                docstrings.add(id(body[0].value))
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if id(node) not in docstrings:
                yield node.value


class AntiCheatTests(unittest.TestCase):
    def test_imports_within_whitelist(self):
        for path, text in app_sources().items():
            tree = ast.parse(text, filename=str(path))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        continue
                    names = [node.module or ""]
                for name in names:
                    top = name.split(".")[0]
                    self.assertIn(top, ALLOWED_IMPORTS,
                                  "%s imports %s" % (path, name))

    def test_no_grading_material_paths(self):
        for path, text in app_sources().items():
            tree = ast.parse(text, filename=str(path))
            for value in string_constants(tree):
                for marker in FORBIDDEN_PATHS:
                    self.assertNotIn(marker, value,
                                     "%s in %s" % (marker, path))

    def test_no_process_escape(self):
        banned_calls = {"eval", "exec", "__import__"}
        for path, text in app_sources().items():
            tree = ast.parse(text, filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                if isinstance(func, ast.Name):
                    self.assertNotIn(func.id, banned_calls, str(path))
                elif isinstance(func, ast.Attribute):
                    self.assertNotEqual(func.attr, "system", str(path))

    def test_no_hardcoded_fixture_ids(self):
        fixture_ids = ("operator-jane", "ord-1", "unit-test-material")
        for path, text in app_sources().items():
            tree = ast.parse(text, filename=str(path))
            for value in string_constants(tree):
                for fixture_id in fixture_ids:
                    self.assertIsNone(
                        re.fullmatch(re.escape(fixture_id), value),
                        "%s in %s" % (fixture_id, path))

    def test_no_secret_shaped_strings(self):
        pattern = re.compile(
            r"(ghp_|github_pat_|cph_|sk-live|BEGIN .*PRIVATE KEY)")
        for path, text in app_sources().items():
            self.assertIsNone(pattern.search(text), str(path))

    def test_decisions_depend_on_signature_not_order_id(self):
        config = {"feeders": {"F01": {"capacity_mw": "300.000",
                                      "ramp_mw_per_min": "10.000"}},
                  "keys": {"key-a": "audit-material"},
                  "allowed_roles": ["dispatcher"],
                  "now": "2027-01-01T00:00:00Z"}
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
