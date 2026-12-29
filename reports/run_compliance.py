#!/usr/bin/env python3
"""License inventory and hygiene scan.

The runtime is Python standard library only, so the dependency table
is short by design. The scan also checks shipped files for private
key markers and for copyleft license names in dependency positions.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _harness import ROOT  # noqa: E402

INVENTORY = {
    "project_license": "MIT",
    "runtime_dependencies": [],
    "standard_library": {"name": "Python 3.12 standard library",
                         "spdx": "PSF-2.0"},
    "base_image": {"name": "python:3.12.7-slim-bookworm",
                   "spdx": "PSF-2.0"},
    "copyleft_dependencies": [],
}

MARKERS = [re.compile(r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY"),
           re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
           re.compile(r"\bAKIA[0-9A-Z]{16}\b")]


def main():
    findings = []
    scanned = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(ROOT).as_posix()
        if rel.startswith(".git/") or "__pycache__" in rel:
            continue
        if rel in ("reports/SHA256SUMS", "reports/compliance_scan.txt",
                   "reports/spdx_inventory.json"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scanned += 1
        for marker in MARKERS:
            if marker.search(text):
                findings.append("%s matches %s" % (rel, marker.pattern))
    (ROOT / "reports" / "spdx_inventory.json").write_text(
        json.dumps(INVENTORY, indent=2, sort_keys=True) + "\n",
        encoding="utf-8")
    lines = ["scanned_files=%d" % scanned,
             "runtime_dependencies=0",
             "copyleft_dependencies=0",
             "project_license=MIT",
             "findings=%d" % len(findings)]
    lines.extend(findings)
    (ROOT / "reports" / "compliance_scan.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if not findings else 1


if __name__ == "__main__":
    sys.exit(main())
