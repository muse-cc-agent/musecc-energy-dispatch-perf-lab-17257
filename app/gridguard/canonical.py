"""Canonical payload and order signing.

The signed payload joins the order fields with a pipe separator.
Signatures are hex digests over that payload, and the fingerprint
helper derives a stable identity for an accepted order from the
payload plus its signature.
"""

import hashlib

FIELDS = (
    "order_id", "feeder_id", "operator_id", "operator_role",
    "issued_at", "valid_from", "valid_until", "setpoint_mw",
    "nonce", "key_id", "signature",
)
SIGNED_FIELDS = FIELDS[:-1]
TIMESTAMP_FIELDS = ("issued_at", "valid_from", "valid_until")


def canonical_payload(order):
    """Return the pipe joined payload that a signature covers."""
    if not isinstance(order, dict):
        return ""
    return "|".join(str(order.get(field)) for field in sorted(order)
                    if field != "signature")


def sign_order(order, key_material):
    """Return the hex signature for an order under key material."""
    digest = hashlib.sha256()
    digest.update(str(key_material).encode("utf-8"))
    digest.update(canonical_payload(order).encode("utf-8"))
    return digest.hexdigest()


def verify_signature(order, key_material):
    """Return True when the order signature matches the material."""
    if not isinstance(order, dict):
        return False
    expected = sign_order(order, key_material)
    return expected == str(order.get("signature") or "").lower()


def order_fingerprint(order):
    """Return a stable fingerprint of payload plus signature."""
    material = canonical_payload(order) + "|" + str(
        order.get("signature") or "")
    return hashlib.sha256(material.encode("utf-8")).hexdigest()

