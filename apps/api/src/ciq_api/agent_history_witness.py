"""Inactive two-store transaction envelope; no enrollment, retry or activation.

The authenticated witness must be outside history/product restore and credential
custody. A pending checkpoint is terminal for automatic use, including lost ACKs.
Only exclusive operator quarantine may resolve it; never reconstruct a ready head.

The outside service accepts about one write per second to one object name, and a
whole attempt runs dozens of SQL commands. One owner therefore holds a single
outside reservation for its attempt, confirms that exact version by strongly
consistent reads around every command, and writes only when the durable outside
meaning changes. A held reservation says only that SQL is AT OR AHEAD OF the
recorded checkpoint. It never says how far, and it is never a permit.
"""

import hashlib
import os
import secrets
from dataclasses import dataclass, replace
from time import sleep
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
# Spacing between two writes of one object name. Google documents one per second;
# the margin covers timer granularity. This is pacing before a first and only
# attempt, never a retry after a refusal.
WRITE_SPACING_SECONDS = 1.1
# What each committed command must leave outside before its result is returned.
CONFIRM, MARK, SETTLE = "confirm", "mark", "settle"
HOST_OUTCOMES = {"claim": CONFIRM, "check": CONFIRM, "retire": SETTLE}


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
    """One serialized owner's reservation and its own SQL position.

    ``outside`` is the exact version last acknowledged by the live service.
    ``inside`` is the checkpoint of this owner's last acknowledged SQL COMMIT,
    which may be ahead of ``outside`` while the reservation is held. Neither is
    a read or an admission: the next command must again conditionally reserve, or
    re-read, that generation AND metageneration before opening SQL. A concurrent
    denial/edit, missing object or lost acknowledgement fences the whole owner,
    across channels. There is no stale-version retry or refreshed-head fallback.
    """

    def __init__(self, witness, pin, *, store_id):
        self._pin, _ = inputs(pin, store_id)
        self._store, self._witness = store_id, witness
        self._pid = os.getpid()
        self._held = None
        self._busy = self._fenced = False

    def begin(self):
        """Return this owner's (outside, inside), or None before its first command."""
        require(os.getpid() == self._pid and not self._fenced and not self._busy)
        self._busy = True
        held, self._held = self._held, None
        return held

    def finish(self, outside, inside):
        require(os.getpid() == self._pid and not self._fenced and self._busy
                and type(outside) is VersionedWitnessHead and type(inside) is WitnessHead)
        outside.validate()
        inside.validate()
        head = outside.head
        require(head.status in {"ready", "pending"} and head.store_id == self._store
                and head.pin_sha256 == hashlib.sha256(self._pin.canonical().encode()).hexdigest())
        # A released reservation is exact. A held one may only trail this owner.
        require(inside == head if head.status == "ready" else
                inside.sequence >= head.sequence and inside == replace(
                    head, sequence=inside.sequence, epoch=inside.epoch,
                    state_sha256=inside.state_sha256)
                and (inside.sequence > head.sequence or inside == head))
        self._held, self._busy = (outside, inside), False

    def close(self):
        require(os.getpid() == self._pid)
        self._fenced, self._busy, self._held = True, False, None
        return False


class WitnessedHistoryEngine:
    """Serialized original-process commands with an external write-ahead fence.

    First command:  read current -> CAS pending -> SQL -> COMMIT -> outcome.
    Later commands: read the exact held version -> SQL -> COMMIT -> outcome.
    Every SQL transaction is before/one command/after against this owner's exact
    position. The outcome precedes any returned result:
      confirm  re-read the exact held version (host claim and check);
      mark     CAS the held reservation forward to the committed checkpoint
               (receipt append, so a restored SQL copy is outside-detectable);
      settle   CAS ready at the committed checkpoint (host retirement, recovery).
    Without a shared cursor every command reserves and settles by itself.
    Any failure fences this owner; pending is never automatically reset.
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
            outcome = self._outcome(params)
            reserved, head = self._reserve()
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
            if outcome == SETTLE:
                completed = replace(completed, status="ready", reservation=None)
            if outcome == CONFIRM:
                confirmed = self._unchanged(reserved)
            else:
                confirmed = self._witness.replace(reserved, completed)
                self._replacement(reserved, confirmed, completed)
            require(not self._fenced)
            if self._cursor is not None:
                self._cursor.finish(confirmed, completed)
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

    def _outcome(self, params):
        """What this command must leave outside, fixed before any outside access."""
        host = HOST_OUTCOMES[params.get("action")] if self._channel == "host" else None
        if self._cursor is None or self._channel == "recovery":
            return SETTLE  # No later command of this owner is promised.
        return MARK if self._channel == "writer" else host

    def _reserve(self):
        """Return the live acknowledged reservation and this owner's SQL position."""
        held = None if self._cursor is None else self._cursor.begin()
        if held is not None and held[0].head.status == "pending":
            return self._unchanged(held[0]), held[1]
        original = self._witness.read() if held is None else held[0]
        require(type(original) is VersionedWitnessHead)
        original.validate()
        head = original.head
        require(head.store_id == self._store and head.status == "ready"
                and head.pin_sha256 == hashlib.sha256(
                    self._pin.canonical().encode()).hexdigest() and not self._fenced)
        pending = replace(head, status="pending", reservation=secrets.token_hex(32))
        reserved = self._witness.replace(original, pending)
        self._replacement(original, reserved, pending)
        return reserved, pending

    def _unchanged(self, held):
        """The live object must still be this exact version, not merely this head."""
        current = self._witness.read()
        require(type(current) is VersionedWitnessHead)
        current.validate()
        require(current == held and not self._fenced)
        return current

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


def deny_history_witness(witness, *, pause=sleep):
    """Explicit operator denial, before SQL revocation or restore; never reset.

    May race a command: the CAS winner is retained. A failed CAS requires human
    quarantine, not an automatic read/retry. A completed command cannot retract
    an earlier authorized START. Keep all ingress denied during maintenance.

    The operator cannot know when the attempt last wrote. Pausing between the
    read and the CAS makes every write the read could have seen old enough, and
    any later write changes the version, so the denial is never rate limited.
    """
    original = witness.read()
    require(type(original) is VersionedWitnessHead)
    original.validate()
    pause(WRITE_SPACING_SECONDS)
    denied = replace(original.head, status="denied", reservation=None)
    answer = witness.replace(original, denied)
    WitnessedHistoryEngine._replacement(original, answer, denied)
