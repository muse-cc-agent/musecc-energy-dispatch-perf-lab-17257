"""Bounded retry for infrastructure calls.

Postgres and Redis containers become healthy before the API does,
but a connection can still race a restart. Short bounded retries
with a growing pause absorb that race without hiding a real outage
behind an endless loop.
"""

import time
from dataclasses import dataclass


@dataclass
class RetryPolicy:
    """Attempts and pause growth for one retrying call."""

    attempts: int = 5
    base_delay_s: float = 0.2
    max_delay_s: float = 2.0

    def delay_for(self, attempt):
        return min(self.max_delay_s, self.base_delay_s * (2 ** attempt))


def call_with_retry(fn, policy=None):
    """Call fn until it succeeds or the policy attempts run out."""
    policy = policy or RetryPolicy()
    last_error = None
    for attempt in range(max(1, policy.attempts)):
        try:
            return fn()
        except Exception as exc:
            last_error = exc
            if attempt + 1 < policy.attempts:
                time.sleep(policy.delay_for(attempt))
    raise last_error


def policy_dict(policy):
    """Return a JSON friendly spelling of a retry policy."""
    policy = policy or RetryPolicy()
    return {"attempts": policy.attempts,
            "base_delay_s": policy.base_delay_s,
            "max_delay_s": policy.max_delay_s}


def describe_policy(policy):
    """Return a one line operator spelling of a retry policy."""
    data = policy_dict(policy)
    return ("attempts=%d base_delay_s=%s max_delay_s=%s"
            % (data["attempts"], data["base_delay_s"],
               data["max_delay_s"]))
