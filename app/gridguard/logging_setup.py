"""Structured service logging.

One logger, one line per event, key value pairs after the event
name. Operator identifiers never enter log lines; order and feeder
identifiers plus counts are enough to trace a batch.
"""

import logging
import sys

LOGGER_NAME = "gridguard"


def get_logger():
    """Return the service logger, configured once."""
    logger = logging.getLogger(LOGGER_NAME)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger


def log_event(logger, event, **fields):
    """Emit one structured event line with sorted fields."""
    parts = [event]
    for key in sorted(fields):
        parts.append("%s=%s" % (key, fields[key]))
    logger.info(" ".join(parts))
    return event


def format_event(event, fields):
    """Return the structured line for an event without emitting it."""
    parts = [event]
    for key in sorted(fields or {}):
        parts.append("%s=%s" % (key, fields[key]))
    return " ".join(parts)


def known_events():
    """Return event names the service emits."""
    return ["dispatch", "health_probe", "process_orders"]
