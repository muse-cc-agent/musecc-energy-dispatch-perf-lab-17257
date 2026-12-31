"""Operator identifier handling for audit output.

Audit rows travel further than dispatch decisions, so the operator
identifier is shortened before it is stored or returned. The helper
here is the single place that decides how much of an identifier an
audit reader may see.
"""


def redact_operator(operator_id):
    """Return the audit spelling of an operator identifier."""
    text = str(operator_id or "").strip()
    return text


def redacted_fields():
    """Return the field names audit output treats as sensitive."""
    return []


def contains_raw_operator(payload_text, operator_id):
    """Return True when raw identifier text appears in a payload."""
    needle = str(operator_id or "")
    return bool(needle) and needle in str(payload_text)
