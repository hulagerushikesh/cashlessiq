"""Inactive private history capture under a trusted exclusive operator.

Only an already admitted directory descriptor is accepted. Its ancestry, source
freshness, exclusion of nonparticipating writers and host/filesystem integrity
remain the caller's responsibility. Journal transactions share one nonblocking
lock with capture. No path discovery, host lease, runner or dispatch permit.
"""

import os
import stat
from contextlib import ExitStack
from dataclasses import dataclass, field

from ciq_api import agent_single_call_recovery as recovery
from ciq_api.agent_single_call_journal import (
    HISTORY_LOCK,
    ReviewedCallPin,
    locked_single_call_history,
)

ERROR = "single_call_history_files_unavailable"
JOURNAL = "single-call.sqlite3"
RECORD = "single-call-history.json"


def require(value):
    if not value:
        raise ValueError(ERROR)


def identity(info):
    # Reads may update atime. Changes to content, mode, links or the namespace
    # must not be concealed by resetting the size/mtime of a changed file.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def directory_copy(directory_fd, owner_uid):
    require(type(directory_fd) is int and directory_fd >= 0
            and type(owner_uid) is int and 0 <= owner_uid < 2**31)
    descriptor = os.dup(directory_fd)
    try:
        info = os.fstat(descriptor)
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == owner_uid
                and stat.S_IMODE(info.st_mode) == 0o700 and info.st_nlink > 0)
        return descriptor, info
    except BaseException:
        os.close(descriptor)
        raise


@dataclass(frozen=True)
class CapturedHistory:
    """Private evidence bytes, never proof of freshness or execution authority."""

    image: bytes = field(repr=False)
    record: bytes = field(repr=False)


def _read_private_file(directory_fd, owner_uid, name, minimum, maximum):
    """Only fixed internal callers select a filename or bound."""
    with ExitStack() as owned:
        directory, before = directory_copy(directory_fd, owner_uid)
        owned.callback(os.close, directory)
        expected = {name}
        if name == JOURNAL:
            expected.add(HISTORY_LOCK)
            owned.enter_context(locked_single_call_history(directory, owner_uid=owner_uid))
        require(set(os.listdir(directory)) == expected)
        named = os.stat(name, dir_fd=directory, follow_symlinks=False)
        require(stat.S_ISREG(named.st_mode) and named.st_uid == owner_uid
                and named.st_dev == before.st_dev and named.st_nlink == 1
                and stat.S_IMODE(named.st_mode) == 0o600
                and minimum <= named.st_size <= maximum)
        source = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=directory)
        owned.callback(os.close, source)
        require(identity(os.fstat(source)) == identity(named))
        chunks, offset = [], 0
        # Five bounded reads cover a maximum-sized file plus an EOF check.
        # Unexpected repeated short reads fail closed instead of polling forever.
        for _ in range(5):
            chunk = os.pread(source, 65_536, offset)
            if not chunk:
                break
            chunks.append(chunk)
            offset += len(chunk)
            require(offset <= named.st_size)
        else:
            raise ValueError(ERROR)
        require(offset == named.st_size and identity(os.fstat(source)) == identity(named))
        require(identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
                == identity(named) and set(os.listdir(directory)) == expected
                and identity(os.fstat(directory)) == identity(before)
                and identity(os.fstat(source)) == identity(named))
        return b"".join(chunks)


def capture_single_call_history(directory_fd: int, *, owner_uid: int,
                                pin: ReviewedCallPin) -> CapturedHistory:
    """Read one protected, quiescent journal using original no-follow handles.

    The caller must exclude all writers for this entire operation, admit the
    directory's protected ancestry and externally bound potentially blocked OS
    calls. The same nonblocking original-lock-file flock as the journal excludes its
    cooperating transactions for the entire read. Other writers still require
    external exclusion. Namespace/metadata rechecks do not establish
    a lease or defend against a hostile kernel/root owner. The original caller
    descriptor remains open; all owned descriptors are closed. Freshness after
    capture still requires the caller's continuing exclusive custody.
    """
    try:
        pin = recovery.reviewed_pin(pin)
        image = _read_private_file(directory_fd, owner_uid, JOURNAL, 100, recovery.MAX_IMAGE)
        return CapturedHistory(image, recovery.retain_single_call_history(image, pin))
    except Exception:
        raise ValueError(ERROR) from None


def read_single_call_history(directory_fd: int, *, owner_uid: int, pin: ReviewedCallPin,
                             retained_sha256: str) -> bytes:
    """Read existing private evidence selected by an independent trusted digest.

    This does not select the latest record, restore a journal or permit dispatch.
    A directory alongside the product database is not independent retention.
    """
    try:
        pin = recovery.reviewed_pin(pin)
        require(recovery.is_digest(retained_sha256))
        raw = _read_private_file(directory_fd, owner_uid, RECORD, 1, recovery.MAX_RECORD)
        recovery.retained_history(raw, retained_sha256, pin)
        return raw
    except Exception:
        raise ValueError(ERROR) from None


def store_single_call_history(raw: bytes, directory_fd: int, *, owner_uid: int,
                              pin: ReviewedCallPin) -> str:
    """Create one fixed private record in a fresh separately admitted directory.

    File and directory fsync plus readback precede success. Failures retain all
    created bytes for review; nothing is removed, replaced, adopted or retried.
    The returned content digest is not an independently selected baseline or
    proof of off-host custody/latestness. The operator must establish both.
    The caller must own an exclusive lease and externally bound filesystem I/O.
    """
    directory = destination = None
    try:
        pin = recovery.reviewed_pin(pin)
        require(type(raw) is bytes and 0 < len(raw) <= recovery.MAX_RECORD)
        digest = recovery.digest(raw)
        # Self-hashing here checks canonical structure only, never provenance.
        recovery.retained_history(raw, digest, pin)
        require(type(owner_uid) is int and owner_uid == os.geteuid())
        directory, before = directory_copy(directory_fd, owner_uid)
        require(os.listdir(directory) == [])
        destination = os.open(RECORD, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                              | os.O_NONBLOCK | os.O_CLOEXEC, 0o600, dir_fd=directory)
        created = os.fstat(destination)
        require(stat.S_ISREG(created.st_mode) and created.st_uid == owner_uid
                and created.st_dev == before.st_dev and created.st_nlink == 1
                and created.st_size == 0 and stat.S_IMODE(created.st_mode) == 0o600)
        require(os.write(destination, raw) == len(raw))
        os.fsync(destination)
        written = os.fstat(destination)
        require(written.st_size == len(raw) and identity(written)[:6] == identity(created)[:6]
                and os.pread(destination, recovery.MAX_RECORD + 1, 0) == raw)
        require(os.listdir(directory) == [RECORD]
                and identity(os.stat(RECORD, dir_fd=directory, follow_symlinks=False))
                == identity(written))
        os.fsync(directory)
        # The new entry changes directory timestamps/size, but never its owner,
        # permissions, device or original inode. Directory link counts can
        # include regular entries on APFS, so creation may change that count.
        current_directory = os.fstat(directory)
        require(identity(current_directory)[:5] == identity(before)[:5]
                and current_directory.st_nlink > 0
                and os.listdir(directory) == [RECORD]
                and identity(os.fstat(destination)) == identity(written)
                and identity(os.stat(RECORD, dir_fd=directory, follow_symlinks=False))
                == identity(written))
        return digest
    except Exception:
        raise ValueError(ERROR) from None
    finally:
        try:
            if destination is not None:
                os.close(destination)
        finally:
            if directory is not None:
                os.close(directory)


def assess_single_call_files(journal_directory_fd: int, retained_directory_fd: int, *,
                             journal_owner_uid: int, retained_owner_uid: int,
                             pin: ReviewedCallPin,
                             retained_sha256: str) -> recovery.RecoveryAssessment:
    """Compare separately selected private evidence before reading current history.

    Invalid retained custody fails with no assessment. Unavailable, changing or
    unsafe current history quarantines the full allowance without repairing it.
    Both directories require trusted admission and exclusive custody throughout;
    this helper acquires neither lease nor off-host/latest-history proof. No
    returned assessment can authorize dispatch, refund, retry or publication.
    """
    try:
        pin = recovery.reviewed_pin(pin)
        retained = read_single_call_history(retained_directory_fd, owner_uid=retained_owner_uid,
                                           pin=pin, retained_sha256=retained_sha256)
        try:
            current = capture_single_call_history(journal_directory_fd,
                                                  owner_uid=journal_owner_uid, pin=pin).image
        except Exception:
            current = None
        return recovery.assess_single_call_history(current, pin=pin, retained=retained,
                                                   retained_sha256=retained_sha256)
    except Exception:
        raise ValueError(ERROR) from None
