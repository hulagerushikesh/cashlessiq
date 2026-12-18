"""Inactive original installed-runtime admission, beneath coordinator ownership.

The separately selected inventory is checked without loading installed code.
Both the mount and its filesystem must be read-only: a read-only bind over a
writable filesystem is insufficient. Trusted root exclusion, OS provenance,
current consent, containment, credentials and independent history remain the
enclosing authority's duty. No entry point installs, mounts or selects this.
"""

import hashlib
import json
import os
import re
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Protocol

from ciq_api import agent_runtime_inventory as inventory
from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_single_call_journal import ReviewedCallPin

ERROR = "single_call_runtime_unavailable"
INSTALL = Path("/opt/cashlessiq-agent")
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
MAX_MOUNTS = 1_048_576


def require(value):
    if not value:
        raise ValueError(ERROR)


def read_proc(path, maximum):
    # Fixed proc paths, never record-supplied selectors. The caller must provide
    # external bounds for OS calls; a byte limit cannot preempt a blocked read.
    with open(path, "rb") as stream:
        raw = stream.read(maximum + 1)
    require(len(raw) <= maximum)
    return raw


def mount_id(descriptor):
    lines = read_proc(f"/proc/self/fdinfo/{descriptor}", 4096).splitlines()
    values = [line.split() for line in lines if line.startswith(b"mnt_id:")]
    require(len(values) == 1 and len(values[0]) == 2 and values[0][1].isdigit())
    return values[0][1]


def runtime_mount(raw, descriptor):
    """One exact original mount, no overmount or nested runtime filesystem."""
    require(type(raw) is bytes and len(raw) <= MAX_MOUNTS)
    selected = []
    for line in raw.splitlines():
        parts = line.split()
        require(len(parts) >= 10 and parts.count(b"-") == 1)
        separator = parts.index(b"-")
        require(separator >= 6 and len(parts) == separator + 4)
        target = parts[4]
        require(not target.startswith(bytes(INSTALL) + b"/"))
        if target == bytes(INSTALL):
            require(parts[0].isdigit() and parts[0] == mount_id(descriptor)
                    and parts[3] == b"/"
                    and {b"ro", b"nosuid", b"nodev"} <= set(parts[5].split(b","))
                    and b"rw" not in parts[5].split(b",")
                    and b"ro" in parts[-1].split(b",")
                    and b"rw" not in parts[-1].split(b","))
            selected.append(line)
    require(len(selected) == 1)
    return selected[0]


class RuntimeHostAuthority(Protocol):
    """Trusted conditions excluding this original runtime check and later gates.

    Independently authenticate the selected revision/record/build provenance,
    current exact-pin consent, effective host policy, original latest history
    and exclusion of remounters, backing-store writers and other activation.
    A restored or uncertain host is never fresh. No request may supply this.
    """

    def admit(self, pin: ReviewedCallPin) -> Literal["fresh", "recovery", "denied"]: ...


class OwnedSingleCallRuntime:
    """Retain original namespace, ancestors, mount and reviewed runtime identity.

    Compose as authority for OwnedSingleCallHostLease and close LAST, after all
    roles, inputs and coordinator ownership. Never remount, repair or adopt a
    replacement, even byte-identical. A fault permanently fences this instance.
    This checks the installed tree, not OS loader/libraries, kernel or storage
    authenticity. Trusted serialized root custody must exclude check/use races.
    """

    def __init__(self):
        self._directories = []
        self._pin = self._authority = self._pid = self._namespace = self._mount = None
        self._ready = self._closed = self._fenced = False

    @classmethod
    def prepare(cls, pin: ReviewedCallPin, authority: RuntimeHostAuthority, *,
                record: bytes, record_sha256: str, revision: str,
                wheel_manifest_sha256: str, native_manifest_sha256: str):
        owned = cls()
        try:
            require(sys.platform == "linux" and os.getuid() == os.geteuid() == 0)
            require(type(pin) is ReviewedCallPin)
            pin = ReviewedCallPin.model_validate(pin.model_dump(mode="python", warnings=False))
            require(pin.protocol == "prepared-single-provider-call-v2")
            now = datetime.now(UTC)
            require(pin.starts_at <= now and (pin.ends_at - now).total_seconds() >= 18)
            for value, size in ((revision, 40), (record_sha256, 64),
                                (wheel_manifest_sha256, 64), (native_manifest_sha256, 64)):
                require(type(value) is str and re.fullmatch(f"[a-f0-9]{{{size}}}", value))
            require(type(record) is bytes and 0 < len(record) <= inventory.MAX_RECORD
                    and hashlib.sha256(record).hexdigest() == record_sha256)
            owned._pin, owned._authority, owned._pid = pin, authority, os.getpid()
            owned._admitted()
            owned._namespace = os.readlink("/proc/self/ns/mnt")
            root = owned._directory(None, "/")
            opt = owned._directory(root, "opt")
            runtime = owned._directory(opt, "cashlessiq-agent")
            owned._mount = runtime_mount(read_proc("/proc/self/mountinfo", MAX_MOUNTS), runtime)
            owned._check()
            entries = inventory.inventory(runtime, INSTALL)
            expected = json.dumps({
                "schema": "agent-installed-runtime-v1", "revision": revision,
                "wheel_manifest_sha256": wheel_manifest_sha256,
                "native_manifest_sha256": native_manifest_sha256,
                "activation": "disabled", "scope": sorted(inventory.ROOTS), "entries": entries,
            }, sort_keys=True, separators=(",", ":")).encode() + b"\n"
            require(record == expected)
            owned._check()
            owned._ready = True
            # admit() itself brackets the final local proof; its first remote
            # sample also follows the completed inventory verification.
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
        self._directories.append((parent, name, descriptor, None))
        original = inventory.identity(os.fstat(descriptor))
        self._directories[-1] = parent, name, descriptor, original
        self._check_directories()
        return descriptor

    def _check_directories(self):
        for parent, name, descriptor, original in self._directories:
            item = os.fstat(descriptor)
            require(stat.S_ISDIR(item.st_mode) and item.st_uid == item.st_gid == 0
                    and not item.st_mode & 0o7022 and item.st_nlink > 0
                    and not os.get_inheritable(descriptor)
                    and inventory.identity(item)[:5] == original[:5]
                    and inventory.identity(os.stat(name, dir_fd=parent,
                                                    follow_symlinks=False))[:5] == original[:5])

    def _admitted(self):
        value = self._authority.admit(self._pin)
        require(type(value) is str and value == "fresh")

    def _check(self):
        require(os.getpid() == self._pid
                and os.readlink("/proc/self/ns/mnt") == self._namespace)
        self._check_directories()
        parent, name, descriptor, original = self._directories[-1]
        require(inventory.identity(os.fstat(descriptor)) == original
                and os.fstatvfs(descriptor).f_flag & os.ST_RDONLY
                and runtime_mount(read_proc("/proc/self/mountinfo", MAX_MOUNTS), descriptor)
                == self._mount)
        # An overmount can expose the same inode on a different mount. Verify a
        # fresh path handle against the retained description's original mount ID.
        probe = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
        try:
            require(inventory.identity(os.fstat(probe)) == original
                    and mount_id(probe) == mount_id(descriptor)
                    and os.fstatvfs(probe).f_flag & os.ST_RDONLY)
        finally:
            os.close(probe)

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
        """Original local runtime proof, never independent dispatch authority."""
        require(self._ready and not self._closed and not self._fenced
                and type(pin) is ReviewedCallPin and pin == self._pin)
        now = datetime.now(UTC)
        require(self._pin.starts_at <= now < self._pin.ends_at)
        self._check()

    def close(self):
        self._closed = self._fenced = True
        directories, self._directories = self._directories, []
        interrupted = None
        for _, _, descriptor, _ in reversed(directories):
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
