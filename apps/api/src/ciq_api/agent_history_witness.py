"""Inactive two-store transaction envelope; no enrollment, retry or activation.

The authenticated witness must be outside history/product restore and credential
custody. A pending checkpoint is terminal for automatic use, including lost ACKs.
Only exclusive operator quarantine may resolve it; never reconstruct a ready head.
"""

import hashlib
import os
import secrets
from dataclasses import dataclass, replace
from uuid import UUID

from ciq_api.agent_single_call_history_store import exact, inputs

ERROR = "single_call_history_witness_unavailable"
PROTOCOL = "single-call-history-witness-v1"
COMMANDS = {
    "writer": {"SELECT ciq_agent_history.append(:pin,:store,:previous,:record)"},
    "recovery": {"SELECT ciq_agent_history.fence(:pin,:store)",
                 "SELECT ciq_agent_history.latest(:pin,:store)"},
    "host": {"SELECT ciq_agent_history.host(:pin,:store,:capability,:nonce,:action)"},
}


def require(value):
    if not value:
        raise ValueError(ERROR)


def digest(value):
    require(type(value) is str and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))
    return value


@dataclass(frozen=True, repr=False)
class WitnessHead:
    """Private external checkpoint, never a permit or a database backup field."""

    store_id: UUID
    pin_sha256: str
    sequence: int
    epoch: str
    state_sha256: str
    status: str = "ready"
    reservation: str | None = None

    def validate(self):
        require(type(self.store_id) is UUID and self.store_id.int != 0)
        for value in (self.pin_sha256, self.epoch, self.state_sha256):
            digest(value)
        require(type(self.sequence) is int and 0 <= self.sequence < 2**63-1
                and type(self.status) is str and self.status in {"ready", "pending", "denied"})
        require((self.status == "pending") == (self.reservation is not None))
        if self.reservation is not None:
            digest(self.reservation)

    def document(self):
        self.validate()
        return {"protocol": PROTOCOL, "store_id": str(self.store_id),
                "pin_sha256": self.pin_sha256, "sequence": self.sequence,
                "epoch": self.epoch, "state_sha256": self.state_sha256,
                "status": self.status, "reservation": self.reservation,
                "activation": "disabled", "dispatch_allowed": False}

    @classmethod
    def parse(cls, value):
        require(type(value) is dict)
        head = cls(UUID(value["store_id"]), value["pin_sha256"], value["sequence"],
                   value["epoch"], value["state_sha256"], value["status"], value["reservation"])
        exact(value, head.document())
        return head


@dataclass(frozen=True, repr=False)
class VersionedWitnessHead:
    generation: int
    head: WitnessHead
    metageneration: int = 1

    def validate(self):
        require(type(self.generation) is int and 0 < self.generation < 2**64
                and type(self.metageneration) is int and 0 < self.metageneration < 2**64
                and type(self.head) is WitnessHead)
        self.head.validate()


def checkpoint(answer, pin, store, sequence, epoch):
    require(type(answer) is dict)
    state_hash = digest(answer.get("state_sha256"))
    exact(answer, {"protocol": "single-call-history-checkpoint-v1",
                  "store_id": str(store),
                  "pin_sha256": hashlib.sha256(pin.canonical().encode()).hexdigest(),
                  "sequence": sequence, "epoch": epoch, "state_sha256": state_hash,
                  "activation": "disabled", "dispatch_allowed": False})
    return state_hash


class OriginalWitnessCursor:
    """Share only exact acknowledged versions within one serialized owner.

    A retained version is not a read or an admission. The very next operation
    must conditionally reserve that generation AND metageneration in the live
    outside service before opening SQL. A concurrent denial/edit, missing
    object or lost acknowledgement therefore fences the whole owner, even
    across channels. There is no stale-version retry or refreshed-head fallback.
    """

    def __init__(self, witness, pin, *, store_id):
        self._pin, _ = inputs(pin, store_id)
        self._store, self._witness = store_id, witness
        self._pid = os.getpid()
        self._confirmed = None
        self._busy = self._fenced = False

    def begin(self):
        require(os.getpid() == self._pid and not self._fenced and not self._busy)
        self._busy = True
        confirmed, self._confirmed = self._confirmed, None
        return self._witness.read() if confirmed is None else confirmed

    def finish(self, confirmed):
        require(os.getpid() == self._pid and not self._fenced and self._busy
                and type(confirmed) is VersionedWitnessHead)
        confirmed.validate()
        head = confirmed.head
        require(head.status == "ready" and head.store_id == self._store
                and head.pin_sha256 == hashlib.sha256(self._pin.canonical().encode()).hexdigest())
        self._confirmed, self._busy = confirmed, False

    def close(self):
        require(os.getpid() == self._pid)
        self._fenced, self._busy, self._confirmed = True, False, None
        return False


class WitnessedHistoryEngine:
    """Serialized original-process commands with an external write-ahead fence.

    read current -> CAS pending -> SQL before/one command/after -> SQL COMMIT ->
    CAS ready. Any failure fences this owner; pending is never automatically reset.
    The underlying authenticated engine and witness are separately owned and closed
    LAST by the protected outer launcher. No generic begin/raw SQL is exposed.
    External supervision bounds every callback, network call, COMMIT and close.
    """

    def __init__(self, engine, witness, pin, *, store_id, channel, cursor=None):
        pin, _ = inputs(pin, store_id)
        require(type(channel) is str and channel in COMMANDS)
        self._engine, self._witness = engine, witness
        self._pin, self._store, self._channel = pin, store_id, channel
        self._pid, self._fenced, self._busy = os.getpid(), False, False
        require(cursor is None or (type(cursor) is OriginalWitnessCursor
                and cursor._witness is witness and cursor._pin == pin
                and cursor._store == store_id and cursor._pid == self._pid))
        self._cursor = cursor

    def command(self, statement, params, validate):
        from sqlalchemy import text
        acquired = False
        try:
            require(os.getpid() == self._pid and not self._fenced and not self._busy)
            self._busy = acquired = True
            require(type(statement) is str and statement in COMMANDS[self._channel]
                    and params.get("pin") == self._pin.canonical()
                    and params.get("store") == self._store)
            original = self._witness.read() if self._cursor is None else self._cursor.begin()
            require(type(original) is VersionedWitnessHead)
            original.validate()
            head = original.head
            require(head.store_id == self._store and head.status == "ready"
                    and head.pin_sha256 == hashlib.sha256(
                        self._pin.canonical().encode()).hexdigest() and not self._fenced)
            pending = replace(head, status="pending", reservation=secrets.token_hex(32))
            reserved = self._witness.replace(original, pending)
            self._replacement(original, reserved, pending)
            require(not self._fenced)
            next_epoch = secrets.token_hex(32)
            require(next_epoch != head.epoch)
            scope = {"pin": self._pin.canonical(), "store": self._store,
                     "channel": self._channel, "sequence": head.sequence,
                     "epoch": head.epoch, "next": next_epoch}
            # No database connection (including its identity probe) precedes the
            # independently committed pending checkpoint.
            with self._engine.begin() as db:
                before = db.scalar(text("SELECT ciq_agent_history.checkpoint_open("
                    ":pin,:store,:channel,:sequence,:epoch)"), scope)
                require(checkpoint(before, self._pin, self._store, head.sequence, head.epoch)
                        == head.state_sha256 and not self._fenced)
                result = validate(db.scalar(text(statement), params))
                require(not self._fenced)
                after = db.scalar(text("SELECT ciq_agent_history.checkpoint_close("
                    ":pin,:store,:channel,:sequence,:epoch,:next)"), scope)
                state_hash = checkpoint(after, self._pin, self._store,
                                        head.sequence+1, next_epoch)
            require(not self._fenced)
            completed = replace(head, sequence=head.sequence+1, epoch=next_epoch,
                                state_sha256=state_hash)
            confirmed = self._witness.replace(reserved, completed)
            self._replacement(reserved, confirmed, completed)
            require(not self._fenced)
            if self._cursor is not None:
                self._cursor.finish(confirmed)
            return result  # BOTH stores acknowledged before any dependent action.
        except BaseException as error:
            self._fenced = True
            if self._cursor is not None and os.getpid() == self._pid:
                self._cursor.close()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None
        finally:
            if acquired:
                self._busy = False

    @staticmethod
    def _replacement(before, after, expected):
        require(type(after) is VersionedWitnessHead)
        after.validate()
        require(after.generation != before.generation and after.head == expected)

    def close(self):
        require(os.getpid() == self._pid)
        self._fenced = True
        # No remote fence is implied by releasing local references.
        return False


def deny_history_witness(witness):
    """Explicit operator denial, before SQL revocation or restore; never reset.

    May race a command: the CAS winner is retained. A failed CAS requires human
    quarantine, not an automatic read/retry. A completed command cannot retract
    an earlier authorized START. Keep all ingress denied during maintenance.
    """
    original = witness.read()
    require(type(original) is VersionedWitnessHead)
    original.validate()
    denied = replace(original.head, status="denied", reservation=None)
    answer = witness.replace(original, denied)
    WitnessedHistoryEngine._replacement(original, answer, denied)
