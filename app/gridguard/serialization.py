"""Canonical JSON helpers.

Stored payloads, cache values, checksums, and HTTP responses all
use one JSON spelling: sorted keys, compact separators, UTF 8.
That keeps a decision byte identical whether it lands in Postgres,
Redis, a checkpoint file, or a bench checksum.
"""

import hashlib
import json


def dumps_canonical(payload):
    """Return the canonical JSON spelling of a payload."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False)


def loads_json(text):
    """Parse JSON text, returning None on malformed input."""
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def checksum(payload):
    """Return the SHA256 hex digest of the canonical spelling."""
    return hashlib.sha256(dumps_canonical(payload).encode("utf-8")).hexdigest()


def read_ndjson(path):
    """Read newline delimited JSON objects from a file path."""
    rows = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_ndjson(path, rows):
    """Write rows as newline delimited canonical JSON."""
    with open(path, "w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(dumps_canonical(row) + "\n")
    return len(rows)


def round_trip(payload):
    """Return a payload after a JSON round trip."""
    return json.loads(dumps_canonical(payload))


def pretty_json(payload):
    """Return indented JSON for operator facing output."""
    return json.dumps(payload, indent=2, sort_keys=True,
                      ensure_ascii=False)


def payload_size(payload):
    """Return canonical JSON size in bytes."""
    return len(dumps_canonical(payload).encode("utf-8"))


def merge_payloads(base, overlay):
    """Return a shallow merge where overlay keys win."""
    merged = dict(base or {})
    merged.update(overlay or {})
    return merged
