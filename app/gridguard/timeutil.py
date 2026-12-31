"""Timestamp parsing and formatting for dispatch orders.

Wire timestamps are ISO 8601 strings carrying an explicit offset.
Internally every moment is an aware datetime in UTC, and the wire
rendering is the compact Z form with second precision. Keeping the
conversion in one place means the canonical payload, the decision
rows, and the stored state all spell the same instant identically.
"""

from datetime import datetime, timedelta, timezone

UTC = timezone.utc
WIRE_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
FAR_FUTURE = "9999-12-31T23:59:59Z"


def parse_ts(value):
    """Parse an offset bearing ISO 8601 string into UTC, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC)


def format_ts(moment):
    """Render an aware datetime in the compact UTC wire form."""
    return moment.astimezone(UTC).strftime(WIRE_FORMAT)


def normalize_ts(value):
    """Return the wire form of a timestamp string, or None."""
    parsed = parse_ts(value)
    return format_ts(parsed) if parsed is not None else None


def seconds_between(earlier, later):
    """Return signed seconds from earlier to later as a float."""
    return (later - earlier).total_seconds()


def minutes_between(earlier, later):
    """Return signed minutes from earlier to later as a float."""
    return seconds_between(earlier, later) / 60.0


def add_seconds(moment, seconds):
    """Return the moment shifted by a signed number of seconds."""
    return moment + timedelta(seconds=seconds)


def in_window(moment, start, end):
    """Return True when moment lies in the half open window."""
    return start is not None and end is not None and start <= moment < end


def sort_stamp(value):
    """Return a sortable stamp for a raw valid_from value.

    Unparseable values sort after every real instant so malformed
    rows land at the end of a batch instead of crashing the sort.
    """
    parsed = parse_ts(value)
    return format_ts(parsed) if parsed is not None else FAR_FUTURE


def epoch_seconds(moment):
    """Return integer epoch seconds for an aware datetime."""
    return int(moment.astimezone(UTC).timestamp())


def from_epoch_seconds(seconds):
    """Return the UTC datetime for integer epoch seconds."""
    return datetime.fromtimestamp(int(seconds), tz=UTC)
