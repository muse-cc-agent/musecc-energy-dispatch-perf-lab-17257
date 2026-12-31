"""Shared workspace helper for the report runners.

Each run copies app and tests into a throwaway directory so variants
never touch the shipped baseline. Unified diffs are applied by the
pure Python applier below, so verification runs in a bare
python:3.12-slim container with no external diff tools installed.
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

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _diff_path(header_line):
    """Return the repo-relative path from a ---/+++ header, or None."""
    path = header_line[4:].strip().split("\t")[0].strip()
    if path == "/dev/null":
        return None
    parts = Path(path).parts
    if len(parts) > 1 and parts[0] in ("a", "b"):
        path = Path(*parts[1:]).as_posix()
    return path


def apply_unified_diff(work, patch_path):
    """Apply a unified diff under work using only the standard library.

    Supports multiple files and hunks, file creation and deletion via
    /dev/null, renames, and the no-newline-at-end-of-file marker.
    Context and removed lines must match the source exactly, and every
    target must stay inside work. Returns the number of files patched.
    """
    work = Path(work).resolve()
    lines = Path(patch_path).read_text(encoding="utf-8").splitlines(True)
    index = 0
    applied = 0
    while index < len(lines):
        if not lines[index].startswith("--- "):
            index += 1
            continue
        if index + 1 >= len(lines) or not lines[index + 1].startswith("+++ "):
            raise RuntimeError("malformed diff header in %s" % patch_path)
        old_rel = _diff_path(lines[index])
        new_rel = _diff_path(lines[index + 1])
        index += 2
        rel = new_rel if new_rel is not None else old_rel
        if rel is None:
            raise RuntimeError("diff with no target path in %s" % patch_path)
        target = (work / rel).resolve()
        if target != work and work not in target.parents:
            raise RuntimeError("diff target escapes workspace: %s" % rel)
        source_path = (work / old_rel).resolve() if old_rel else target
        if old_rel is not None and work not in source_path.parents:
            raise RuntimeError("diff source escapes workspace: %s" % old_rel)
        if old_rel is None:
            source = []
        else:
            source = source_path.read_text(
                encoding="utf-8").splitlines(True)
        output = []
        src_index = 0
        hunks = 0
        while index < len(lines) and lines[index].startswith("@@ "):
            match = _HUNK_RE.match(lines[index])
            if not match:
                raise RuntimeError("malformed hunk header: %r" % lines[index])
            old_start = int(match.group(1))
            old_count = int(match.group(2)) if match.group(2) else 1
            new_count = int(match.group(4)) if match.group(4) else 1
            index += 1
            hunks += 1
            # A zero-count range starts at the line before the insertion.
            hunk_start = old_start - 1 if old_count else old_start
            if hunk_start < src_index or hunk_start > len(source):
                raise RuntimeError(
                    "hunk for %s starts outside the source" % rel)
            output.extend(source[src_index:hunk_start])
            src_index = hunk_start
            old_seen = 0
            new_seen = 0
            while old_seen < old_count or new_seen < new_count:
                if index >= len(lines):
                    raise RuntimeError("truncated hunk for %s" % rel)
                raw = lines[index]
                index += 1
                if raw in ("\n", "\r\n", ""):
                    prefix, content = " ", raw or "\n"
                elif raw[0] in " +-":
                    prefix, content = raw[0], raw[1:]
                else:
                    raise RuntimeError(
                        "unexpected diff line for %s: %r" % (rel, raw))
                if index < len(lines) and lines[index].startswith("\\"):
                    content = content.rstrip("\r\n")
                    index += 1
                if prefix == "+":
                    output.append(content)
                    new_seen += 1
                    continue
                if src_index >= len(source) or source[src_index] != content:
                    raise RuntimeError(
                        "diff does not apply to %s at source line %d"
                        % (rel, src_index + 1))
                src_index += 1
                old_seen += 1
                if prefix == " ":
                    output.append(content)
                    new_seen += 1
            if old_seen != old_count or new_seen != new_count:
                raise RuntimeError("hunk line counts disagree for %s" % rel)
        if not hunks:
            raise RuntimeError("diff for %s has no hunks" % rel)
        output.extend(source[src_index:])
        if new_rel is None:
            source_path.unlink()
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("".join(output), encoding="utf-8")
            if old_rel is not None and source_path != target:
                source_path.unlink()
        applied += 1
    if not applied:
        raise RuntimeError("no file diffs found in %s" % patch_path)
    return applied


def make_workspace(patch=None, engine_text=None):
    tmp = Path(tempfile.mkdtemp(prefix="gridguard-"))
    work = tmp / "work"
    work.mkdir()
    shutil.copytree(ROOT / "app", work / "app")
    shutil.copytree(ROOT / "tests", work / "tests")
    if patch:
        apply_unified_diff(work, ROOT / patch)
    if engine_text is not None:
        (work / "app" / "gridguard" / "engine.py").write_text(
            engine_text, encoding="utf-8")
    return tmp, work


def run_suite(work, fast=False):
    if fast:
        cmd = [sys.executable, "-m", "unittest",
               "tests.test_dispatch", "tests.test_anti_cheat",
               "tests.test_service"]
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
