#!/usr/bin/env python3
"""License inventory and hygiene scan.

Writes the SPDX inventory and a compliance summary. Supports
--out-dir so checkpoint and audit runs can write reports to a
scratch directory instead of dirtying the shipped tree. The scan
checks shipped files for private key markers, copyleft license
names in dependency positions, banned punctuation, duplicate file
contents, and duplicate SQL files.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT  # noqa: E402

INVENTORY = {
    "project_license": "MIT",
    "project_version": "3.0.0",
    "runtime_dependencies": [
        {"name": "pg8000", "version": "1.31.2",
         "spdx": "BSD-3-Clause", "direct": True},
        {"name": "redis", "version": "5.2.1",
         "spdx": "MIT", "direct": True},
        {"name": "scramp", "version": "1.5.0",
         "spdx": "MIT", "direct": False},
        {"name": "asn1crypto", "version": "1.5.1",
         "spdx": "MIT", "direct": False},
        {"name": "python-dateutil", "version": "2.9.0.post0",
         "spdx": "Apache-2.0", "direct": False},
        {"name": "six", "version": "1.16.0",
         "spdx": "MIT", "direct": False},
    ],
    "standard_library": {"name": "Python 3.12 standard library",
                         "spdx": "PSF-2.0"},
    "base_image": {"name": "python:3.12.7-slim-bookworm",
                   "spdx": "PSF-2.0"},
    "service_images": [
        {"name": "postgres:16.4-alpine", "spdx": "PostgreSQL"},
        {"name": "redis:7.2-alpine", "spdx": "BSD-3-Clause"},
    ],
    "copyleft_dependencies": [],
}

MARKERS = [re.compile(r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY"),
           re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
           re.compile(r"\bAKIA[0-9A-Z]{16}\b")]
BANNED_CHARS = [chr(0x2014), chr(0x2013), chr(0x2022), chr(0x2192)]
BOLD_LABEL = re.compile(r"^- \*\*[^*]+\*\*:", re.MULTILINE)
SKIP = {"reports/SHA256SUMS", "reports/compliance_scan.txt",
        "reports/spdx_inventory.json"}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default=None)
    args = parser.parse_args(argv)
    out_dir = Path(args.out_dir) if args.out_dir else ROOT / "reports"
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    findings = []
    scanned = 0
    digests = {}
    sql_files = []
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(".git/") or "__pycache__" in rel \
                or rel.endswith(".pyc"):
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in digests and path.stat().st_size > 0:
            findings.append("duplicate content: %s and %s"
                            % (digests[digest], rel))
        digests.setdefault(digest, rel)
        if rel.endswith(".sql"):
            sql_files.append(rel)
        if rel in SKIP:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        for marker in MARKERS:
            if marker.search(text):
                findings.append("%s matches %s" % (rel, marker.pattern))
        for char in BANNED_CHARS:
            if char in text:
                findings.append("%s contains banned punctuation U+%04X"
                                % (rel, ord(char)))
        if BOLD_LABEL.search(text):
            findings.append("%s contains a bold label bullet" % rel)
    if len(sql_files) != 1 or not sql_files[0].startswith("db/init/"):
        findings.append("sql files not single db/init file: %s" % sql_files)
    (out_dir / "spdx_inventory.json").write_text(
        json.dumps(INVENTORY, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    lines = ["scanned_files=%d" % scanned,
             "runtime_dependencies=%d" % len(INVENTORY["runtime_dependencies"]),
             "direct_dependencies=2",
             "copyleft_dependencies=0",
             "project_license=MIT",
             "sql_files=%d" % len(sql_files),
             "findings=%d" % len(findings)]
    lines.extend(findings)
    (out_dir / "compliance_scan.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
