"""Inactive retained single-call bookkeeping, never a live execution permit.

Trusted provisioning only; no runner, IPC, route, provider or fake-ledger import.
This journal must remain outside product backups under separately protected
custody. Its owner/parent paths, host and retained history are trusted. Replacing
or rolling back this journal defeats its fence; no claim of off-host durability.
"""

import fcntl
import hashlib
import json
import os
import sqlite3
import stat
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from ciq_api.agent_contracts import Digest, ImmutableContract, canonical_json
from ciq_api.agent_https_process import MAX_PROCESS_SECONDS
from ciq_api.agent_https_transport import MAX_RESPONSE_BYTES, PinnedSinglePostHTTPS, SinglePostHTTPS

ERROR = "single_call_journal_unavailable"
HISTORY_LOCK = "single-call.lock"
HISTORY_FILE = "single-call.sqlite3"
_COUNT = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]


def _require(value):
    if not value:
        raise ValueError(ERROR)


def _instant(value):
    _require(type(value) is datetime and value.tzinfo is not None and value.utcoffset() is not None)
    return value.astimezone(UTC).isoformat()


@contextmanager
def locked_single_call_history(directory, *, owner_uid):
    """Exclude cooperating transactions/captures using one original lock inode.

    A distinct empty file avoids colliding with SQLite's own locks on macOS.
    Never create/adopt a missing lock beside existing history. Caller admits the
    directory/ancestors and excludes uncooperative writers and replacement.
    This is not a host lease, off-host custody or retry permission. Serialize
    ownership; never hand a duplicated/inherited lock description to a competitor.
    All filesystem operations still require external bounds.
    """
    descriptor = None
    try:
        _require(type(directory) is int and directory >= 0 and type(owner_uid) is int
                 and 0 <= owner_uid < 2**31)
        parent = os.fstat(directory)
        _require(stat.S_ISDIR(parent.st_mode) and parent.st_uid == owner_uid
                 and stat.S_IMODE(parent.st_mode) == 0o700 and parent.st_nlink > 0)
        _require(set(os.listdir(directory)) == {HISTORY_FILE, HISTORY_LOCK})
        named = os.stat(HISTORY_LOCK, dir_fd=directory, follow_symlinks=False)
        _require(stat.S_ISREG(named.st_mode) and named.st_uid == owner_uid
                 and named.st_dev == parent.st_dev and named.st_nlink == 1
                 and stat.S_IMODE(named.st_mode) == 0o600 and named.st_size == 0)
        descriptor = os.open(HISTORY_LOCK, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                             | os.O_CLOEXEC, dir_fd=directory)

        def identity(item):
            return (item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_gid,
                    item.st_nlink, item.st_size, item.st_mtime_ns, item.st_ctime_ns)

        def check():
            current = os.fstat(directory)
            _require(identity(os.fstat(descriptor)) == identity(named)
                     and identity(os.stat(HISTORY_LOCK, dir_fd=directory,
                                          follow_symlinks=False)) == identity(named)
                     and identity(current)[:5] == identity(parent)[:5]
                     and current.st_nlink > 0
                     and set(os.listdir(directory)) == {HISTORY_FILE, HISTORY_LOCK})

        check()
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check()
        yield
        check()
    finally:
        if descriptor is not None:
            os.close(descriptor)


class ReviewedCallPin(ImmutableContract):
    """Operator-supplied reviewed pins, not authenticated approval evidence.

    An approval hash cannot verify owner consent. A future protected issuer must
    establish that consent, current clinical authority and these exact pins.
    Units are conservative admission counters, not currency or a billing cap.
    """

    protocol: Literal["prepared-single-provider-call-v1", "prepared-single-provider-call-v2"] = (
        "prepared-single-provider-call-v1"
    )
    grant_id: UUID
    database_id: UUID
    epoch_id: UUID
    operation_id: UUID
    submission_id: UUID
    approval_sha256: Digest
    binding_sha256: Digest
    request_sha256: Digest
    config_sha256: Digest
    source_sha256: Digest
    provider_identity_sha256: Digest
    hostname: str
    address_ipv4: str | None = Field(default=None, strict=True)
    starts_at: AwareDatetime = Field(strict=True)
    ends_at: AwareDatetime = Field(strict=True)
    reserved_units: Annotated[int, Field(strict=True, ge=1, le=1_000_000)]
    # Fits inside the prepared ten-second socket/twelve-second process envelope.
    # This validates an approval ceiling; no request preparation is selected here.
    provider_seconds: Annotated[int, Field(strict=True, ge=1, le=8)]
    max_tokens: Annotated[int, Field(strict=True, ge=256, le=16_000)]

    @model_validator(mode="after")
    def coherent(self):
        _require(timedelta(0) < self.ends_at - self.starts_at <= timedelta(hours=4))
        SinglePostHTTPS(hostname=self.hostname, token="probe", request_sha256=self.request_sha256)
        if self.protocol == "prepared-single-provider-call-v2":
            PinnedSinglePostHTTPS(hostname=self.hostname, token="probe",
                                  request_sha256=self.request_sha256,
                                  address_ipv4=self.address_ipv4)
        else:
            _require(self.address_ipv4 is None)
        return self

    def canonical(self):
        value = self.model_dump(mode="json")
        # Preserve original v1 retained bytes. A v2 destination is mandatory,
        # included in the full pin digest and cannot be removed or changed.
        if self.address_ipv4 is None:
            value.pop("address_ipv4")
        value.update(starts_at=_instant(self.starts_at), ends_at=_instant(self.ends_at))
        return canonical_json(value)


class ReportedTokenUsage(ImmutableContract):
    origin: Literal["unverified-provider-report-v1"] = "unverified-provider-report-v1"
    input_tokens: _COUNT | None
    output_tokens: _COUNT | None


class SingleCallStatus(ImmutableContract):
    phase: Literal["ready", "issued", "observed"]
    reserved_units: _COUNT
    uncertain_units: _COUNT
    issued_at: AwareDatetime | None
    response_sha256: Digest | None
    provider_run_id: str | None = Field(repr=False)
    reported_usage: ReportedTokenUsage | None


_SCHEMA = """
CREATE TABLE single_call (
 id INTEGER PRIMARY KEY CHECK(id=1), pin TEXT NOT NULL,
 phase TEXT NOT NULL CHECK(phase IN ('ready','issued','observed')),
 issued_at TEXT, response_sha256 TEXT, provider_run_id TEXT, usage TEXT,
 CHECK((phase='ready' AND issued_at IS NULL AND response_sha256 IS NULL
        AND provider_run_id IS NULL AND usage IS NULL)
    OR (phase='issued' AND issued_at IS NOT NULL AND response_sha256 IS NULL
        AND provider_run_id IS NULL AND usage IS NULL)
    OR (phase='observed' AND issued_at IS NOT NULL AND response_sha256 IS NOT NULL
        AND provider_run_id IS NOT NULL AND usage IS NOT NULL))
);
CREATE TRIGGER no_delete BEFORE DELETE ON single_call
BEGIN SELECT RAISE(ABORT,'immutable_call'); END;
CREATE TRIGGER forward_only BEFORE UPDATE ON single_call
WHEN NEW.id != OLD.id OR NEW.pin != OLD.pin
 OR NOT ((OLD.phase='ready' AND NEW.phase='issued')
      OR (OLD.phase='issued' AND NEW.phase='observed' AND NEW.issued_at=OLD.issued_at))
BEGIN SELECT RAISE(ABORT,'immutable_call'); END;
"""


class SingleCallJournal:
    """One retained journal/lock pair, one call, one immutable issue/observation.

    No reset, refund, regrant, automatic provisioning, transport or publication.
    An issued row is permanently uncertain for admission accounting, even after
    observing a response. Observation is not provider authentication, financial
    reconciliation, clinical validation or permission to release the allowance.
    """

    def __init__(self, directory: Path, pin: ReviewedCallPin):
        try:
            _require(type(pin) is ReviewedCallPin)
            self._pin = ReviewedCallPin.model_validate(
                pin.model_dump(mode="python", warnings=False),
            )
            self._canonical = self._pin.canonical()
            self.directory = Path(directory)
            self.path = self.directory / HISTORY_FILE
        except Exception:
            raise ValueError(ERROR) from None

    @classmethod
    def provision(cls, directory: Path, pin: ReviewedCallPin):
        journal = cls(directory, pin)
        try:
            # Never adopt/delete a previous file, directory or dangling symlink.
            journal.directory.mkdir(mode=0o700)
            fd = os.open(journal.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            os.close(fd)
            fd = os.open(journal.directory / HISTORY_LOCK,
                         os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            with journal._connection(fresh=True) as db:
                # executescript would implicitly commit BEGIN IMMEDIATE. Execute
                # each complete statement separately so DDL+pin are one commit.
                pending = ""
                for line in _SCHEMA.splitlines(keepends=True):
                    pending += line
                    if sqlite3.complete_statement(pending):
                        db.execute(pending)
                        pending = ""
                _require(not pending.strip())
                db.execute("INSERT INTO single_call VALUES(1,?,'ready',NULL,NULL,NULL,NULL)",
                           (journal._canonical,))
            for path in (journal.directory, journal.directory.parent):
                fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            return journal
        except Exception:
            # A failed/partially acknowledged provision is preserved for review,
            # never repaired or retried as an empty authority automatically.
            raise ValueError(ERROR) from None

    @contextmanager
    def _connection(self, *, fresh=False):
        try:
            with ExitStack() as owned:
                directory = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY
                                    | os.O_NOFOLLOW | os.O_CLOEXEC)
                owned.callback(os.close, directory)
                parent = os.fstat(directory)
                owned.enter_context(locked_single_call_history(directory, owner_uid=os.getuid()))
                named = os.stat(self.path.name, dir_fd=directory, follow_symlinks=False)
                _require(stat.S_ISREG(named.st_mode) and named.st_uid == os.getuid()
                         and named.st_dev == parent.st_dev and named.st_nlink == 1
                         and stat.S_IMODE(named.st_mode) == 0o600
                         and (0 if fresh else 1) <= named.st_size <= 256 * 1024)
                source = os.open(self.path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                                 | os.O_CLOEXEC, dir_fd=directory)
                owned.callback(os.close, source)

                def identity(item):
                    # Size/timestamps change during SQLite's own transaction.
                    return (item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_gid)

                def check_original():
                    current = os.fstat(source)
                    _require(identity(current) == identity(named) and current.st_nlink == 1
                             and current.st_size <= 256 * 1024
                             and identity(os.stat(self.path.name, dir_fd=directory,
                                                  follow_symlinks=False)) == identity(named)
                             and identity(os.fstat(directory)) == identity(parent)
                             and identity(self.directory.lstat()) == identity(parent))

                check_original()
                db = sqlite3.connect(f"file:{quote(str(self.path.absolute()), safe='/')}?mode=rw",
                                     uri=True, timeout=1)
                try:
                    check_original()
                    db.execute("PRAGMA trusted_schema=OFF")
                    db.execute("PRAGMA journal_mode=DELETE")
                    db.execute("PRAGMA synchronous=FULL")
                    db.execute("PRAGMA max_page_count=64")
                    db.execute("BEGIN IMMEDIATE")
                    yield db
                    check_original()
                    db.commit()
                finally:
                    # Close SQLite before releasing the original lock, including
                    # rollback/DELETE sidecar cleanup on failure or cancellation.
                    db.close()
                check_original()
        except Exception:
            raise ValueError(ERROR) from None

    def _row(self, db):
        rows = db.execute("SELECT * FROM single_call LIMIT 2").fetchall()
        _require(len(rows) == 1 and rows[0][:2] == (1, self._canonical))
        return rows[0]

    def issue(self, *, now: datetime):
        """Commit before any remote I/O; returns no reconstructible I/O ticket.

        Caller supplies a trusted current UTC wall clock. The future supervisor
        must also fence clock rollback/deadlines and clinical authority. Any
        exception/commit ambiguity denies dispatch and holds existing history.
        """
        try:
            issued = _instant(now)
            with self._connection() as db:
                row = self._row(db)
                _require(self._pin.starts_at <= now and row[2] == "ready"
                         and now + timedelta(seconds=MAX_PROCESS_SECONDS + 1) <= self._pin.ends_at)
                _require(db.execute(
                    "UPDATE single_call SET phase='issued',issued_at=? "
                    "WHERE id=1 AND phase='ready'",
                    (issued,),
                ).rowcount == 1)
        except Exception:
            raise ValueError(ERROR) from None

    def observe(self, raw: bytes, *, provider_run_id: str, usage: ReportedTokenUsage):
        """Record one trusted caller's raw-response association, not authentication.

        A future authenticated wire/controller must supply this association.
        Never derive an expected provider ID from itself and call that validation.
        This method neither decodes nor publishes a clinical candidate.
        """
        try:
            _require(type(raw) is bytes and 0 < len(raw) <= MAX_RESPONSE_BYTES)
            self.observe_digest(hashlib.sha256(raw).hexdigest(),
                                provider_run_id=provider_run_id, usage=usage)
        except Exception:
            raise ValueError(ERROR) from None

    def observe_digest(self, response_sha256: str, *, provider_run_id: str,
                       usage: ReportedTokenUsage):
        """Record trusted custody's digest without receiving clinical bytes.

        The digest is a caller assertion, not proof of remote execution. This
        shares the same one-observation transition as observe(), never a second
        receipt or a release of uncertain units.
        """
        try:
            _require(type(response_sha256) is str and len(response_sha256) == 64
                     and all(char in "0123456789abcdef" for char in response_sha256))
            _require(type(provider_run_id) is str and 0 < len(provider_run_id) <= 200
                     and all(32 <= ord(char) <= 126 for char in provider_run_id))
            _require(type(usage) is ReportedTokenUsage)
            usage = ReportedTokenUsage.model_validate(
                usage.model_dump(mode="python", warnings=False),
            )
            with self._connection() as db:
                _require(self._row(db)[2] == "issued")
                _require(db.execute(
                    "UPDATE single_call SET phase='observed',response_sha256=?,"
                    "provider_run_id=?,usage=? "
                    "WHERE id=1 AND phase='issued'",
                    (response_sha256, provider_run_id,
                     canonical_json(usage.model_dump(mode="json"))),
                ).rowcount == 1)
        except Exception:
            raise ValueError(ERROR) from None

    @property
    def pin_sha256(self):
        """Construction pin only; status/issue still verify the retained row."""
        return hashlib.sha256(self._canonical.encode()).hexdigest()

    def status(self) -> SingleCallStatus:
        with self._connection() as db:
            _, _, phase, issued, digest, provider_id, usage = self._row(db)
            units = self._pin.reserved_units
            reported = ReportedTokenUsage.model_validate(json.loads(usage)) if usage else None
            return SingleCallStatus(
                phase=phase, reserved_units=units if phase == "ready" else 0,
                uncertain_units=0 if phase == "ready" else units, issued_at=issued,
                response_sha256=digest, provider_run_id=provider_id,
                reported_usage=reported,
            )
