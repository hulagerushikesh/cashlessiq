"""Inactive private history capture under a trusted exclusive operator.

Only an already admitted directory descriptor is accepted. Its ancestry, source
freshness, absence of writers and host/filesystem integrity remain the caller's
responsibility. No path discovery, locking protocol, runner or dispatch permit.
"""

import os
import stat
from dataclasses import dataclass, field

from ciq_api import agent_single_call_recovery as recovery
from ciq_api.agent_single_call_journal import ReviewedCallPin

ERROR = "single_call_history_files_unavailable"
JOURNAL = "single-call.sqlite3"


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


def capture_single_call_history(directory_fd: int, *, owner_uid: int,
                                pin: ReviewedCallPin) -> CapturedHistory:
    """Read one protected, quiescent journal using original no-follow handles.

    The caller must exclude all writers for this entire operation, admit the
    directory's protected ancestry and externally bound potentially blocked OS
    calls. No flock is invented: the journal's existing writers do not use one.
    Namespace/metadata rechecks detect intervening changes but do not establish
    a lease or defend against a hostile kernel/root owner. The original caller
    descriptor remains open; all owned descriptors are closed.
    """
    directory = source = None
    try:
        pin = recovery.reviewed_pin(pin)
        directory, before = directory_copy(directory_fd, owner_uid)
        require(os.listdir(directory) == [JOURNAL])
        named = os.stat(JOURNAL, dir_fd=directory, follow_symlinks=False)
        require(stat.S_ISREG(named.st_mode) and named.st_uid == owner_uid
                and named.st_dev == before.st_dev and named.st_nlink == 1
                and stat.S_IMODE(named.st_mode) == 0o600
                and 100 <= named.st_size <= recovery.MAX_IMAGE)
        source = os.open(JOURNAL, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=directory)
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
        image = b"".join(chunks)
        record = recovery.retain_single_call_history(image, pin)
        require(identity(os.stat(JOURNAL, dir_fd=directory, follow_symlinks=False))
                == identity(named) and os.listdir(directory) == [JOURNAL]
                and identity(os.fstat(directory)) == identity(before)
                and identity(os.fstat(source)) == identity(named))
        return CapturedHistory(image, record)
    except Exception:
        raise ValueError(ERROR) from None
    finally:
        try:
            if source is not None:
                os.close(source)
        finally:
            if directory is not None:
                os.close(directory)
