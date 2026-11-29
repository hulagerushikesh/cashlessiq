"""Offline comparison of retained history; never recover dispatch authority.

Inputs are private, bounded SQLite/record bytes supplied by an exclusive trusted
operator. No paths, file writes, provisioning, SQL authority, provider or runner.
The selected record digest must come from independent retained custody, not the
restored product database or the record itself. This is not off-host durability.
"""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_https_process import MAX_PROCESS_SECONDS
from ciq_api.agent_single_call_journal import (
    _SCHEMA,
    ReportedTokenUsage,
    ReviewedCallPin,
)

ERROR = "single_call_recovery_unavailable"
MAX_IMAGE = 256 * 1024
MAX_RECORD = 4096
PROTOCOL = "single-call-retained-history-v1"


def require(value):
    if not value:
        raise ValueError(ERROR)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def is_digest(value):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{64}", value) is not None


def reviewed_pin(pin):
    require(type(pin) is ReviewedCallPin)
    return ReviewedCallPin.model_validate(pin.model_dump(mode="python", warnings=False))


@dataclass(frozen=True)
class _History:
    phase: str
    issued_at: str | None = field(repr=False)
    response_sha256: str | None = field(repr=False)
    provider_run_id_sha256: str | None = field(repr=False)
    reported_usage: dict | None = field(repr=False)

    def record(self, pin):
        return {
            "protocol": PROTOCOL, "activation": "disabled",
            "pin_sha256": digest(pin.canonical().encode()),
            "phase": self.phase, "issued_at": self.issued_at,
            "response_sha256": self.response_sha256,
            "provider_run_id_sha256": self.provider_run_id_sha256,
            "reported_usage": self.reported_usage,
            # Recovery never releases even a ready-looking reservation.
            "uncertain_units": pin.reserved_units,
        }


def history(phase, issued, response, provider_id_digest, usage, pin):
    require(type(phase) is str and phase in ("ready", "issued", "observed"))
    if phase == "ready":
        require(issued is response is provider_id_digest is usage is None)
    else:
        require(type(issued) is str)
        instant = datetime.fromisoformat(issued)
        require(instant.tzinfo is not None and instant.utcoffset() is not None
                and instant.astimezone(UTC).isoformat() == issued
                and pin.starts_at <= instant
                and instant + timedelta(seconds=MAX_PROCESS_SECONDS + 1) <= pin.ends_at)
        if phase == "issued":
            require(response is provider_id_digest is usage is None)
        else:
            require(is_digest(response) and is_digest(provider_id_digest) and type(usage) is dict)
            reported = ReportedTokenUsage.model_validate(usage)
            require(reported.model_dump(mode="json") == usage)
    return _History(phase, issued, response, provider_id_digest, usage)


def schema(db):
    return db.execute(
        "SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY name",
    ).fetchmany(4)


def snapshot(image, pin):
    """Decode only an isolated in-memory copy, never open a supplied SQLite path.

    Require a quiescent DELETE-mode database image. An operator must establish
    exclusive ownership, absence of sidecars, stable capture and independent
    retention before using these bytes; this function cannot establish that.
    """
    require(type(image) is bytes and 100 <= len(image) <= MAX_IMAGE
            and image[:16] == b"SQLite format 3\0" and image[18:20] == b"\x01\x01")
    with (
        closing(sqlite3.connect(":memory:")) as expected,
        closing(sqlite3.connect(":memory:")) as db,
    ):
        expected.executescript(_SCHEMA)
        db.deserialize(image)
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 16_384)
        db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 16_384)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("PRAGMA query_only=ON")
        require(schema(db) == schema(expected))
        require(db.execute("PRAGMA quick_check").fetchmany(2) == [("ok",)])
        rows = db.execute("SELECT * FROM single_call LIMIT 2").fetchall()
        require(len(rows) == 1 and len(rows[0]) == 7
                and rows[0][:2] == (1, pin.canonical()))
        _, _, phase, issued, response, provider_id, usage = rows[0]
        if provider_id is not None:
            require(type(provider_id) is str and 0 < len(provider_id) <= 200
                    and all(32 <= ord(char) <= 126 for char in provider_id))
            provider_id = digest(provider_id.encode())
        reported = json.loads(usage) if type(usage) is str else usage
        require(usage is None or (type(usage) is str and canonical_json(reported) == usage))
        return history(phase, issued, response, provider_id, reported, pin)


def retain_single_call_history(image: bytes, pin: ReviewedCallPin) -> bytes:
    """Return private canonical evidence, not a permit, backup or live receipt.

    The caller must durably retain the bytes and select their digest separately.
    No success here claims that off-host custody or capture freshness exists.
    """
    try:
        pin = reviewed_pin(pin)
        raw = canonical_json(snapshot(image, pin).record(pin)).encode() + b"\n"
        require(len(raw) <= MAX_RECORD)
        return raw
    except Exception:
        raise ValueError(ERROR) from None


def retained_history(raw, expected_sha256, pin):
    require(is_digest(expected_sha256) and type(raw) is bytes and 0 < len(raw) <= MAX_RECORD
            and digest(raw) == expected_sha256)
    value = json.loads(raw)
    require(type(value) is dict)
    item = history(value["phase"], value["issued_at"], value["response_sha256"],
                   value["provider_run_id_sha256"], value["reported_usage"], pin)
    # Exact canonical bytes reject duplicate/extra keys and coercible counters.
    require(raw == canonical_json(item.record(pin)).encode() + b"\n")
    return item


@dataclass(frozen=True)
class RecoveryAssessment:
    outcome: Literal["held", "quarantined"]
    uncertain_units: int
    activation: Literal["disabled"] = field(default="disabled", init=False)
    dispatch_allowed: Literal[False] = field(default=False, init=False)


def assess_single_call_history(image: bytes | None, *, pin: ReviewedCallPin,
                               retained: bytes, retained_sha256: str) -> RecoveryAssessment:
    """Compare original issued history or quarantine; never reconstruct ready.

    An independently retained issued row can progress to one observed row with
    the original issue time. An observed row must match exactly. Missing, invalid,
    rolled-back or contradictory history and every ready baseline quarantine the
    full allowance. Even a matching result gives no retry/refund/publication.
    Invalid independent evidence raises the fixed error before reading the image.
    """
    try:
        pin = reviewed_pin(pin)
        original = retained_history(retained, retained_sha256, pin)
        try:
            current = snapshot(image, pin)
        except Exception:
            current = None
        compatible = (
            original.phase in ("issued", "observed") and current is not None
            and current.phase in ("issued", "observed")
            and original.issued_at == current.issued_at
            and (original.phase == "issued" or original == current)
        )
        return RecoveryAssessment("held" if compatible else "quarantined", pin.reserved_units)
    except Exception:
        raise ValueError(ERROR) from None
