"""Shared workspace helper for the report runners.

Each run copies app and tests into a throwaway directory so variants
never touch the shipped baseline. A patch is applied with patch -p1
inside that copy, then the unittest suite runs against it.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def make_workspace(patch=None, engine_text=None):
    tmp = Path(tempfile.mkdtemp(prefix="gridguard-"))
    work = tmp / "work"
    work.mkdir()
    shutil.copytree(ROOT / "app", work / "app")
    shutil.copytree(ROOT / "tests", work / "tests")
    if patch:
        with open(ROOT / patch, "rb") as handle:
            proc = subprocess.run(["patch", "-p1", "-s"], cwd=work,
                                  stdin=handle, capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError("patch failed: %s" % proc.stderr.decode())
    if engine_text is not None:
        (work / "app" / "gridguard" / "engine.py").write_text(
            engine_text, encoding="utf-8")
    return tmp, work


def run_suite(work, fast=False):
    if fast:
        cmd = [sys.executable, "-m", "unittest",
               "tests.test_dispatch", "tests.test_anti_cheat"]
    else:
        cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
    env = dict(os.environ, PYTHONPATH="app", PYTHONDONTWRITEBYTECODE="1")
    started = time.perf_counter()
    proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True,
                          text=True, timeout=300)
    elapsed = time.perf_counter() - started
    match = re.search(r"Ran (\d+) tests", proc.stderr)
    failures = re.search(r"FAILED \(failures=(\d+)", proc.stderr)
    return {
        "exit_code": proc.returncode,
        "tests_ran": int(match.group(1)) if match else 0,
        "failures": int(failures.group(1)) if failures else 0,
        "elapsed_s": round(elapsed, 3),
        "output_tail": "\n".join((proc.stderr or proc.stdout).splitlines()[-6:]),
    }
