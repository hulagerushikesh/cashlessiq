"""Rebuild the retained SQL state of a session that finished, from its own receipts.

A session that published, recovered and retired leaves nothing uncertain on the
machine, so collecting its history needs no paid start. The rebuilt value is a claim
only: the next session's first SQL step reads the real database in the same shape and
stops before anything is armed if a single byte differs.
"""

import hashlib
import json
from uuid import UUID

from ciq_api.agent_single_call_recovery import ReviewedCallPin, canonical_json, history


def published_history(identity, ready, published, readback):
    """Return the evidence `retired_evidence_sql` reads after a complete retirement."""
    def require(ok, label):
        if not ok:
            raise RuntimeError("finished session: " + label)

    pin = ReviewedCallPin.model_validate_json(ready["pin"])
    issued = history("issued", json.loads(published["record"])["issued_at"],
                     None, None, None, pin)
    raws = (ready["record"], canonical_json(issued.record(pin)) + "\n", published["record"])
    records = [
        {"operation_id": str(pin.operation_id), "sequence": number, "raw": raw,
         "sha256": hashlib.sha256(raw.encode()).hexdigest()}
        for number, raw in enumerate(raws, 1)
    ]
    checkpoint = readback["checkpoint"]
    require(readback["records"] == 3 and readback["claims"] == 1
            and readback["fenced"] is True and readback["consent"] is False
            and readback["record"] == raws[-1]
            and readback["record_sha256"] == published["sha256"] == records[-1]["sha256"],
            "final readback is not one retired publication")
    require(UUID(checkpoint["store_id"]) == UUID(identity["installation"]["store_id"])
            and checkpoint["pin_sha256"] == hashlib.sha256(ready["pin"].encode()).hexdigest(),
            "readback belongs to another store or attempt")
    return {
        "installation": identity["installation"] | {"enabled": False},
        "principals": [item | {"enabled": False} for item in identity["principals"]],
        "attempt": {"operation_id": str(pin.operation_id), "pin": ready["pin"],
                    "enabled": True, "fenced": True, "sequence": 3,
                    "head_sha256": records[-1]["sha256"]},
        "records": records, "consent": False, "claims": 1,
        "checkpoint": {"sequence": checkpoint["sequence"], "epoch": checkpoint["epoch"],
                       "transaction_open": False, "used": False},
    }
