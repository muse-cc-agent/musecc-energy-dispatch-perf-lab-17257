"""State checkpoint files.

A checkpoint is the public gate state plus a checksum, written as
canonical JSON. Resuming verifies the checksum before trusting the
document, so a truncated or hand edited file fails loudly instead
of silently resetting replay memory.
"""

import json
from pathlib import Path

from .errors import GateError
from .serialization import checksum, dumps_canonical
from .state import public_state


def checkpoint_document(state):
    """Return the checkpoint document for an internal state."""
    public = public_state(state)
    return {"state": public, "checksum": checksum(public)}


def write_checkpoint(path, state):
    """Write a checkpoint document and return its checksum."""
    document = checkpoint_document(state)
    Path(path).write_text(dumps_canonical(document) + "\n",
                          encoding="utf-8")
    return document["checksum"]


def read_checkpoint(path):
    """Read and verify a checkpoint, returning the public state."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    public = document.get("state")
    if not isinstance(public, dict):
        raise GateError("checkpoint state missing")
    if document.get("checksum") != checksum(public):
        raise GateError("checkpoint checksum mismatch")
    return public


def verify_document(document):
    """Return True when a checkpoint document checksum matches."""
    if not isinstance(document, dict):
        return False
    public = document.get("state")
    return isinstance(public, dict) \
        and document.get("checksum") == checksum(public)


def checkpoint_summary(state):
    """Return counts describing a checkpoint state document."""
    public = public_state(state)
    return {
        "nonces": len(public["seen_nonces"]),
        "orders": len(public["seen_orders"]),
        "feeders": sorted(public["last_setpoint"]),
        "checksum": checksum(public),
    }
