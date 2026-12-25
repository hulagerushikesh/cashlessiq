"""Compare one retained SQL attempt with its permanently denied outside record.

Since the one-reservation release an attempt writes outside only when the durable
meaning changes. An interrupted attempt can therefore leave SQL AHEAD of the outside
record, and that is safe. SQL BEHIND it means the database was rolled back.
Standard library only, offline, and never an approval.
"""

import hashlib
import json
from uuid import UUID


def steps_ahead(history, outside):
    """Return how many SQL steps the outside record trails, or refuse the pair."""
    def require(ok, label):
        if not ok:
            raise RuntimeError("retained attempt and outside record: " + label)

    head = json.loads(outside["metadata"]["checkpoint"])
    checkpoint = history["checkpoint"]
    require(head["status"] == "denied" and head["reservation"] is None, "not denied")
    require(UUID(head["store_id"]) == UUID(history["installation"]["store_id"]),
            "different store")
    require(head["pin_sha256"] == hashlib.sha256(
        history["attempt"]["pin"].encode()).hexdigest(), "different attempt")
    require(all(type(value) is int and value >= 0
                for value in (head["sequence"], checkpoint["sequence"])), "invalid step")
    ahead = checkpoint["sequence"] - head["sequence"]
    require(ahead >= 0, "database is behind, which means a rollback")
    # Every step draws a fresh epoch, so epochs agree exactly when the steps do.
    require((checkpoint["epoch"] == head["epoch"]) is (ahead == 0), "epoch differs")
    return ahead
