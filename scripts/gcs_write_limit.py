"""Google's published same-name write limit for the synthetic storage service.

Cloud Storage accepts about one write per second to one object name. Short
bursts are often accepted first, then a write is refused with 429 and is not
applied. The three live agent runs stopped on exactly that refusal, while the
free rehearsal passed because its storage service accepted unlimited writes.

https://docs.cloud.google.com/storage/quotas
https://docs.cloud.google.com/storage/docs/objects#namespace

This is a rehearsal model, not a measurement of the live service. Burst 1 is the
documented limit and the default. Burst 8 approximates the 25 December 2026 run
(11 writes in 2.93 seconds accepted, the 12th refused). The live burst varies.
"""

import os
from threading import Lock
from time import monotonic

ENVIRONMENT = "CIQ_GCS_WRITE_BURST"
BURSTS = {"1": 1, "8": 8, "unlimited": None}
REFILL_PER_SECOND = 1.0
REFUSAL = {
    "error": {
        "code": 429,
        "message": "The object exceeded the rate limit for object mutation operations.",
        "errors": [{"domain": "usageLimits", "reason": "rateLimitExceeded"}],
    }
}


class SameNameWriteLimit:
    """One token bucket per exact object name; a refused write costs nothing."""

    def __init__(self, burst=1, *, clock=monotonic):
        assert burst is None or (type(burst) is int and burst >= 1)
        self.burst, self._clock = burst, clock
        self._buckets, self._lock = {}, Lock()
        self.accepted = self.refused = 0

    def admit(self, name):
        assert type(name) is str and name
        with self._lock:
            now = self._clock()
            if self.burst is not None:
                tokens, last = self._buckets.get(name, (float(self.burst), now))
                tokens = min(float(self.burst), tokens + (now - last) * REFILL_PER_SECOND)
                admitted = tokens >= 1
                self._buckets[name] = (tokens - admitted, now)
                if not admitted:
                    self.refused += 1
                    return False
            self.accepted += 1
            return True


def configured_limit():
    """Strict unless a rehearsal explicitly names another allowance."""
    return SameNameWriteLimit(BURSTS[os.environ.get(ENVIRONMENT, "1")])
