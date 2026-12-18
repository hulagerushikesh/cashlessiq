"""Inactive, original root coordinator ownership; never consent or recovery proof.

Only cooperating entries using this fixed gate are excluded. The independent
authority must still exclude other activation/writers, authenticate current
consent, immutable runtime/containment and original history. A kernel lock is
lost on process death, not a durable or off-host execution fence. All filesystem
and authority calls require external bounds. No installed entry selects this.
"""

import fcntl
import hashlib
import os
import stat
import sys
from datetime import UTC, datetime
from typing import Literal, Protocol

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_single_call_journal import ReviewedCallPin

ERROR = "single_call_lease_unavailable"
PARENT = "ciq-agent-host"
FILE = "single-call.lease"
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def require(value):
    if not value:
        raise ValueError(ERROR)


def identity(item):
    return (item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_gid,
            item.st_nlink, item.st_size, item.st_mtime_ns, item.st_ctime_ns)


class IndependentHostAuthority(Protocol):
    """Trusted conditions excluding this lease and not-yet-delivered inputs.

    Verify exact-pin current consent, immutable installation/effective policy,
    original history and exclusion of nonparticipating writers/activation. A
    restored/uncertain host is never fresh, even with a ready-looking journal.
    These conditions must hold before acquisition and throughout legal original
    execution/history progression. No HTTP/IPC supplied authority is accepted.
    """

    def admit(self, pin: ReviewedCallPin) -> Literal["fresh", "recovery", "denied"]: ...


class OwnedSingleCallHostLease:
    """One original process, fixed namespace and locked original description.

    Compose this admission wrapper beneath DeliveredSingleCallInputs; retain it
    through all original-owner cleanup and input descriptor release. A failed or
    closed lease cannot be revived. Existing/partial evidence prevents another
    acquisition even after the lock holder exits. No unlink/retry/adoption path.
    Caller serialization and exclusion of root/same-UID outsiders are required.
    """

    def __init__(self):
        self._directories = []
        self._fd = self._original = self._pin = self._authority = self._pid = None
        self._ready = self._fenced = self._closed = False

    @classmethod
    def acquire(cls, pin: ReviewedCallPin, authority: IndependentHostAuthority):
        owned = cls()
        try:
            require(sys.platform == "linux" and os.getuid() == os.geteuid() == 0)
            require(type(pin) is ReviewedCallPin)
            pin = ReviewedCallPin.model_validate(pin.model_dump(mode="python", warnings=False))
            require(pin.protocol == "prepared-single-provider-call-v2")
            now = datetime.now(UTC)
            require(pin.starts_at <= now and (pin.ends_at - now).total_seconds() >= 18)
            owned._pin, owned._authority, owned._pid = pin, authority, os.getpid()
            owned._admitted()
            root = owned._directory(None, "/")
            run = owned._directory(root, "run")
            parent = owned._directory(run, PARENT)
            require(stat.S_IMODE(os.fstat(parent).st_mode) == 0o700
                    and not os.listdir(parent))
            owned._admitted()
            owned._check_directories()
            # The fixed name is exclusive BEFORE writing. Interrupted acquisition
            # leaves review evidence, including a zero-length or partial file.
            owned._fd = os.open(FILE, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                                | os.O_NONBLOCK | os.O_CLOEXEC, 0o600, dir_fd=parent)
            fcntl.flock(owned._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            os.fchmod(owned._fd, 0o600)
            pin_digest = hashlib.sha256(pin.canonical().encode()).hexdigest()
            raw = (canonical_json({"protocol": "ciq-original-host-lease-v1",
                                   "activation": "disabled",
                                   "pin_sha256": pin_digest})
                   + "\n").encode()
            remaining = memoryview(raw)
            while remaining:
                count = os.write(owned._fd, remaining)
                require(count > 0)
                remaining = remaining[count:]
            os.fsync(owned._fd)
            os.fsync(parent)
            item = os.fstat(owned._fd)
            require(stat.S_ISREG(item.st_mode) and item.st_uid == item.st_gid == 0
                    and item.st_dev == os.fstat(parent).st_dev and item.st_nlink == 1
                    and stat.S_IMODE(item.st_mode) == 0o600 and item.st_size == len(raw)
                    and os.pread(owned._fd, len(raw) + 1, 0) == raw)
            owned._original = identity(item)
            owned._ready = True
            require(owned.admit(pin) == "fresh")
            return owned
        except BaseException as error:
            try:
                owned.close()
            except BaseException as cleanup_error:
                if isinstance(error, Exception) and not isinstance(cleanup_error, Exception):
                    raise
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _directory(self, parent, name):
        descriptor = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
        # Register BEFORE fstat so even failed inspection retains cleanup duty.
        self._directories.append((parent, name, descriptor, None))
        original = identity(os.fstat(descriptor))
        self._directories[-1] = parent, name, descriptor, original
        self._check_directories()
        return descriptor

    def _check_directories(self):
        for parent, name, descriptor, original in self._directories:
            item = os.fstat(descriptor)
            require(stat.S_ISDIR(item.st_mode) and item.st_uid == item.st_gid == 0
                    and not item.st_mode & 0o7022 and item.st_nlink > 0
                    and identity(item)[:5] == original[:5]
                    and identity(os.stat(name, dir_fd=parent,
                                         follow_symlinks=False))[:5] == original[:5])

    def _admitted(self):
        value = self._authority.admit(self._pin)
        require(type(value) is str and value == "fresh")

    def _check_ownership(self):
        require(os.getpid() == self._pid)
        self._check_directories()
        parent = self._directories[-1][2]
        require(os.listdir(parent) == [FILE]
                and identity(os.fstat(self._fd)) == self._original
                and identity(os.stat(FILE, dir_fd=parent,
                                     follow_symlinks=False)) == self._original
                and not os.get_inheritable(self._fd))
        # flock has no ownership query. A DIFFERENT open description must fail
        # immediately; never reacquire on the original and conceal a lost lock.
        # Contention alone cannot identify a holder. The original description
        # stays private to this trusted process and outsiders must be excluded.
        probe = os.open(FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                        dir_fd=parent)
        try:
            require(identity(os.fstat(probe)) == self._original)
            try:
                fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                raise ValueError(ERROR)
            require(identity(os.fstat(self._fd)) == self._original
                    and identity(os.stat(FILE, dir_fd=parent,
                                         follow_symlinks=False)) == self._original)
        finally:
            os.close(probe)
        self._check_directories()

    def admit(self, pin):
        if not self._ready or self._closed or self._fenced:
            return "denied"
        try:
            require(type(pin) is ReviewedCallPin and pin == self._pin)
            self._admitted()
            self._check_local(pin)
            self._admitted()
            return "fresh"
        except BaseException as error:
            remember_refusal(error)
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            return "denied"

    def _check_local(self, pin):
        """Original lease proof; the enclosing owner must check independent authority."""
        require(self._ready and not self._closed and not self._fenced
                and type(pin) is ReviewedCallPin and pin == self._pin)
        now = datetime.now(UTC)
        require(self._pin.starts_at <= now < self._pin.ends_at)
        self._check_ownership()

    def close(self):
        """Release last, after role/input cleanup; preserve every evidence path."""
        self._fenced = self._closed = True
        directories, descriptor = self._directories, self._fd
        self._directories, self._fd = [], None
        descriptors = [entry[2] for entry in directories]
        if descriptor is not None:
            descriptors.append(descriptor)
        interrupted = None
        for descriptor in reversed(descriptors):
            try:
                os.close(descriptor)
            except BaseException as error:
                if (interrupted is None or (isinstance(interrupted, Exception)
                                           and not isinstance(error, Exception))):
                    interrupted = error
        if interrupted is not None:
            if not isinstance(interrupted, Exception):
                raise interrupted
            raise ValueError(ERROR) from None
