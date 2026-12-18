"""Inactive private-input handoff for an independently admitted original host.

No credential acquisition, consent issuer, host lease, recovery authority or
launcher is supplied. The trusted caller excludes all activation and same-UID
writers throughout delivery/use, externally bounds syscalls, and retains this
object until original process cleanup. No HTTP/CLI entry imports this module.
"""

import json
import os
import secrets
import stat
import sys
from datetime import UTC, datetime
from typing import Literal, Protocol

from pydantic import SecretStr

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_https_transport import PinnedSinglePostHTTPS
from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_runner import SingleCallPlan

ERROR = "single_call_inputs_unavailable"
# Fixed selectors only. Credential material never selects a path, UID or command.
TARGETS = (
    ("ciq-agent-single-call", "receipt.json", 53003, 4096),
    ("ciq-agent-custody", "single-call.json", 53002, 8192),
    ("ciq-agent-provider", "plan.json", 53004, 4096),
    ("ciq-agent-provider", "identity.pat", 53004, 8192),
)
FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def require(value):
    if not value:
        raise ValueError(ERROR)


def identity(item):
    return (item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_gid,
            item.st_nlink, item.st_size, item.st_mtime_ns, item.st_ctime_ns)


class InputHostAuthority(Protocol):
    """Trusted independent conditions, excluding this helper's input-file checks.

    Before delivery: current exact-pin consent, exclusive host lease, immutable
    installation/effective containment, original history, and exclusion of all
    activation/same-UID writers. During use: current authority for the legal
    original launch/history progression. A restored or uncertain host is never
    fresh. Do not require these not-yet-delivered files in the underlying check:
    the returned wrapper adds their original-file admission. This protocol
    supplies no implementation and accepts no HTTP/IPC authority source.
    """

    def admit(self, pin: ReviewedCallPin) -> Literal["fresh", "recovery", "denied"]: ...


class DeliveredSingleCallInputs:
    """Retain original published inodes; fresh checks never adopt replacements.

    Implements only the private-input portion of HostAuthority, composing with
    an independent trusted authority for consent, lease, immutable installation,
    original history and effective containment. Matching files grant none of
    those. A new object cannot adopt existing files, even byte-identical ones.
    """

    def __init__(self):
        # No implicit delivery or discovery. Only deliver() returns a usable one.
        self._directories, self._files = [], []
        self._pin = self._authority = None
        self._ready = self._fenced = self._closed = False

    @classmethod
    def deliver(cls, pin: ReviewedCallPin, custody: SingleCallPlan,
                token: SecretStr, authority: InputHostAuthority, *, receipt_history=None):
        """Publish once from protected in-memory material; never print/return it.

        The caller authenticates the source and actual credential/identity
        association separately. Every partial/late failure retains filesystem
        evidence, releases handles and returns no usable admission object.
        """
        owned = cls()
        try:
            require(sys.platform == "linux" and os.getuid() == os.geteuid() == 0)
            require(type(pin) is ReviewedCallPin and type(custody) is SingleCallPlan
                    and type(token) is SecretStr)
            pin = ReviewedCallPin.model_validate(pin.model_dump(mode="python", warnings=False))
            custody = SingleCallPlan.model_validate(
                custody.model_dump(mode="python", warnings=False))
            require(pin.protocol == "prepared-single-provider-call-v2" and custody.pin == pin)
            now = datetime.now(UTC)
            require(pin.starts_at <= now and (pin.ends_at - now).total_seconds() >= 18)
            # Reuse the actual transport's non-network token/host validation.
            PinnedSinglePostHTTPS(hostname=pin.hostname, address_ipv4=pin.address_ipv4,
                                  request_sha256=pin.request_sha256,
                                  token=token.get_secret_value())
            canonical = json.loads(pin.canonical())
            receipt = {"protocol": "ciq-single-call-receipt-v1", "pin": canonical}
            if receipt_history is not None:
                from ciq_api.agent_single_call_history_bridge import HistoryBridgeBinding
                require(type(receipt_history) is HistoryBridgeBinding)
                receipt = {"protocol": "ciq-single-call-receipt-v2", "pin": canonical,
                           "history": receipt_history.model_dump(mode="json")}
            plans = (
                canonical_json(receipt),
                canonical_json({**custody.model_dump(mode="json", exclude={"password", "pin"}),
                                "password": custody.password.get_secret_value(), "pin": canonical}),
                canonical_json({"protocol": "ciq-private-provider-v2", "pin": canonical}),
                token.get_secret_value(),
            )
            raw = tuple(value.encode("ascii" if index == 3 else "utf-8")
                        for index, value in enumerate(plans))
            require(all(0 < len(value) <= target[3]
                        for value, target in zip(raw, TARGETS, strict=True)))
            owned._pin, owned._authority = pin, authority
            owned._admitted()
            root = owned._directory(None, "/")
            run = owned._directory(root, "run")
            parents = {name: owned._directory(run, name) for name in dict.fromkeys(
                target[0] for target in TARGETS)}
            # A retained staging leaf is uncertain earlier delivery, even when
            # no final name exists. Never resume it with a new object. Only the
            # independently prepared IPC directory may precede these inputs.
            for name, parent in parents.items():
                allowed = set() if name == "ciq-agent-custody" else {"ipc"}
                require(set(os.listdir(parent)) <= allowed)
            # Refuse any existing final name BEFORE publishing the first secret.
            for parent, name, _uid, _maximum in TARGETS:
                try:
                    os.stat(name, dir_fd=parents[parent], follow_symlinks=False)
                except FileNotFoundError:
                    continue
                raise ValueError(ERROR)
            owned._admitted()
            for (parent, name, uid, _maximum), value in zip(TARGETS, raw, strict=True):
                owned._check_files()
                owned._publish(parents[parent], name, uid, value)
                owned._check_files()
                # This post-publication proof is also the fresh independent
                # admission immediately preceding the next file's local check.
                owned._admitted()
            owned._ready = True
            require(owned.admit(pin) == "fresh")
            return owned
        except BaseException as error:
            owned._fenced = True
            try:
                owned.close()
            except BaseException as cleanup_error:
                # Attempted every release; do not mask the original cancellation.
                if isinstance(error, Exception) and not isinstance(cleanup_error, Exception):
                    raise
                if isinstance(error, Exception):
                    raise ValueError(ERROR) from None
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _directory(self, parent, name):
        fd = os.open(name, FLAGS, dir_fd=parent)
        try:
            original = identity(os.fstat(fd))
        except BaseException:
            os.close(fd)
            raise
        self._directories.append((parent, name, fd, original))
        self._check_files()
        return fd

    def _check_files(self):
        for parent, name, fd, original in self._directories:
            current = os.fstat(fd)
            require(stat.S_ISDIR(current.st_mode) and current.st_uid == current.st_gid == 0
                    and not current.st_mode & 0o7022 and current.st_nlink > 0)
            # Directory contents change during delivery/IPC; its original inode,
            # ownership and protection must not change or disappear from its path.
            require(identity(current)[:5] == original[:5]
                    and identity(os.stat(name, dir_fd=parent,
                                         follow_symlinks=False))[:5] == original[:5])
        for parent, name, fd, original in self._files:
            require(identity(os.fstat(fd)) == original
                    and identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) == original)

    def _admitted(self):
        result = self._authority.admit(self._pin)
        require(type(result) is str and result == "fresh")

    def _publish(self, parent, name, uid, raw):
        temporary = ".pending-" + secrets.token_hex(16)
        fd = os.open(temporary, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                     | os.O_CLOEXEC, 0o600, dir_fd=parent)
        try:
            remaining = memoryview(raw)
            while remaining:
                count = os.write(fd, remaining)
                require(count > 0)
                remaining = remaining[count:]
            os.fchown(fd, uid, uid)
            os.fchmod(fd, 0o600)
            os.fsync(fd)
            item = os.fstat(fd)
            require(stat.S_ISREG(item.st_mode) and item.st_uid == item.st_gid == uid
                    and stat.S_IMODE(item.st_mode) == 0o600 and item.st_nlink == 1
                    and item.st_size == len(raw))
            os.link(temporary, name, src_dir_fd=parent, dst_dir_fd=parent,
                    follow_symlinks=False)  # No replacement, including dangling links.
            os.unlink(temporary, dir_fd=parent)
            os.fsync(parent)
            final = os.fstat(fd)
            require(final.st_nlink == 1 and identity(final)[:5] == identity(item)[:5]
                    and final.st_size == len(raw) and os.pread(fd, len(raw) + 1, 0) == raw)
            item = os.fstat(fd)
            require(identity(item) == identity(final))
            # Retain only read-only, non-inheritable original file descriptions.
            retained = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
                               | os.O_CLOEXEC, dir_fd=parent)
            self._files.append((parent, name, retained, identity(item)))
        finally:
            os.close(fd)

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
        """Original private-file proof, without issuing independent authority."""
        require(self._ready and not self._closed and not self._fenced
                and type(pin) is ReviewedCallPin and pin == self._pin)
        now = datetime.now(UTC)
        require(self._pin.starts_at <= now < self._pin.ends_at)
        self._check_files()

    def close(self):
        """Release all original descriptors; leave every private path untouched."""
        self._fenced = self._closed = True
        files, directories = self._files, self._directories
        self._files, self._directories = [], []
        interrupted = None
        for _parent, _name, fd, _identity in reversed(directories + files):
            try:
                os.close(fd)
            except BaseException as error:
                if (interrupted is None or (isinstance(interrupted, Exception)
                                           and not isinstance(error, Exception))):
                    interrupted = error
        if interrupted is not None:
            if not isinstance(interrupted, Exception):
                raise interrupted
            raise ValueError(ERROR) from None
