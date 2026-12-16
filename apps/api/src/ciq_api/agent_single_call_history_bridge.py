"""Inactive receipt -> original root coordinator history barrier.

The receipt UID has no network credentials. Its local COMMIT is followed by an
independently captured record and guarded outside/SQL COMMIT in the coordinator,
BEFORE either receipt ACK. Polling is serialized with host supervision; no worker
thread, fallback, journal provisioning, reconnect/retry or activation is supplied.
"""

import re
import secrets
import select
import socket
import stat
import struct
from contextlib import ExitStack
from time import monotonic
from typing import Annotated, Literal

from pydantic import Field

from ciq_api import agent_single_call_recovery as recovery
from ciq_api.agent_contracts import Digest, ImmutableContract
from ciq_api.agent_history_broker import peer_alive
from ciq_api.agent_history_witness import WitnessedHistoryEngine
from ciq_api.agent_linux_abi import os
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary, read_path
from ciq_api.agent_single_call_history_files import capture_single_call_history
from ciq_api.agent_single_call_history_store import append_single_call_history, inputs
from ciq_api.agent_single_call_peer import (
    ENDPOINT as RECEIPT_ENDPOINT,
)
from ciq_api.agent_single_call_peer import (
    IPC_SECONDS,
    RECEIPT_UID,
    _guard,
    _receive,
    _remaining,
    _send,
)
from ciq_api.agent_single_call_role import OwnedSingleCallRole

ENDPOINT = RECEIPT_ENDPOINT.with_name("history.sock")
REQUEST, RESPONSE = b"CIQ-HISTORY-BARRIER-1\n", b"CIQ-HISTORY-COMMITTED-1\n"
ERROR = "single_call_history_bridge_unavailable"
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC


def require(value):
    if not value:
        raise ValueError(ERROR)


class HistoryBridgeBinding(ImmutableContract):
    unit: Annotated[str, Field(pattern=r"^ciq-single-attempt-[0-9a-f]{32}\.service$")]
    invocation: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
    coordinator_pid: Annotated[int, Field(strict=True, gt=1)]
    nonce: Digest
    ready_sha256: Digest


class _Message(ImmutableContract):
    protocol: Literal["single-call-history-barrier-v1"]
    binding: HistoryBridgeBinding
    pin_sha256: Digest
    phase: Literal["issued", "observed"]
    record_sha256: Digest
    activation: Literal["disabled"] = "disabled"
    dispatch_allowed: Literal[False] = False


def _peer(connection, uid, pid=None):
    actual_pid, actual_uid, actual_gid = struct.unpack(
        "3i", connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    require(actual_pid > 1 and actual_uid == actual_gid == uid
            and (pid is None or actual_pid == pid))
    return actual_pid


def _alive(fd, pid):
    require(type(fd) is int and fd >= 3 and not os.get_inheritable(fd))
    require(re.findall(rb"^Pid:\s+(\d+)$", read_path(f"/proc/self/fdinfo/{fd}"), re.M)
            == [str(pid).encode()])
    poll = select.poll()
    poll.register(fd, select.POLLIN)
    require(not poll.poll(0))


def _directory_identity(fd):
    item = os.fstat(fd)
    require(stat.S_ISDIR(item.st_mode) and item.st_uid == RECEIPT_UID
            and stat.S_IMODE(item.st_mode) == 0o700 and item.st_nlink > 0)
    return item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_gid


def _socket_identity(item):
    require(stat.S_ISSOCK(item.st_mode) and item.st_uid == item.st_gid == 0
            and stat.S_IMODE(item.st_mode) == 0o666 and item.st_nlink == 1)
    return item.st_dev, item.st_ino, item.st_mode, item.st_uid, item.st_gid


def _parents():
    # Only fixed no-follow components. The receipt UID can deny service by
    # unlinking its IPC entry; it cannot impersonate the selected root PID.
    with ExitStack() as owned:
        fd = os.open("/", DIRECTORY)
        owned.callback(os.close, fd)
        item = os.fstat(fd)
        require(item.st_uid == 0 and not item.st_mode & 0o022)
        for part in ENDPOINT.parts[1:-1]:
            fd = os.open(part, DIRECTORY, dir_fd=fd)
            owned.callback(os.close, fd)
            item = os.fstat(fd)
            require(item.st_uid in (0, RECEIPT_UID) and not item.st_mode & 0o022)


class ReceiptHistoryClient:
    """Receipt-only barrier; original root peer authenticated before any payload.

    Takes a duplicate of an already admitted journal directory; the original
    remains the caller's. Every fault consumes this client. A lost ACK retains
    local/outside uncertainty and cannot be retried by reconstructing an object.
    """

    def __init__(self, pin, binding, directory_fd):
        self._directory = None
        self._closed = False
        self._pid = os.getpid()
        self._index = 0
        try:
            _guard(RECEIPT_UID)
            self._pin = recovery.reviewed_pin(pin)
            require(type(binding) is HistoryBridgeBinding)
            self._binding = HistoryBridgeBinding.model_validate_json(binding.model_dump_json())
            require(self._binding.invocation != "0"*32)
            self._directory = os.dup(directory_fd)
            self._identity = _directory_identity(self._directory)
        except BaseException as error:
            try:
                self.close()
            except BaseException as cleanup:
                if isinstance(error, Exception) and not isinstance(cleanup, Exception):
                    raise
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def commit(self, phase):
        require(os.getpid() == self._pid)
        connection, pidfd = None, None
        try:
            require(not self._closed and self._index < 2
                    and phase == ("issued", "observed")[self._index])
            self._index += 1  # Consume BEFORE capture/connect, including lost ACK.
            end = monotonic() + IPC_SECONDS
            _guard(RECEIPT_UID)
            require(_directory_identity(self._directory) == self._identity)
            captured = capture_single_call_history(self._directory, owner_uid=RECEIPT_UID,
                                                   pin=self._pin)
            item = recovery.retained_history(captured.record, recovery.digest(captured.record),
                                             self._pin)
            require(item.phase == phase)
            message = _Message(protocol="single-call-history-barrier-v1", binding=self._binding,
                pin_sha256=recovery.digest(self._pin.canonical().encode()), phase=phase,
                record_sha256=recovery.digest(captured.record))
            _parents()
            _socket_identity(ENDPOINT.lstat())
            connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            connection.settimeout(_remaining(end))
            connection.connect(str(ENDPOINT))
            pid = _peer(connection, 0, self._binding.coordinator_pid)
            pidfd = os.pidfd_open(pid, 0)
            peer_alive(pidfd, pid, self._binding.unit)
            _send(connection, REQUEST, message, end)
            answer = _receive(connection, RESPONSE, _Message, end)
            require(answer == message)
            peer_alive(pidfd, pid, self._binding.unit)
            require(_directory_identity(self._directory) == self._identity)
            _remaining(end)
        except BaseException as error:
            self._closed = True
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None
        finally:
            try:
                _release(connection, pidfd)
            except BaseException:
                self._closed = True
                raise

    def close(self):
        require(os.getpid() == self._pid)
        self._closed = True
        fd, self._directory = self._directory, None
        if fd is not None:
            os.close(fd)


def _release(connection, fd):
    # Attempt both originals, preserving cancellation. No descriptor close retry.
    import sys
    active, failed = sys.exception(), None
    for close in ([connection.close] if connection is not None else []) + (
            [lambda: os.close(fd)] if fd is not None else []):
        try:
            close()
        except BaseException as error:
            if failed is None or not isinstance(error, Exception):
                failed = error
    if active is not None and not isinstance(active, Exception):
        return
    if failed is not None:
        if not isinstance(failed, Exception):
            raise failed
        raise ValueError(ERROR) from None


class OwnedReceiptHistoryBridge:
    """Original root listener, directory and receipt pidfd; one issue/observe pair.

    prepare() must follow the committed host claim, before private input delivery
    or any role allocation. The ready digest comes from protected enrollment,
    never the restored journal. The supplied writer MUST be the guarded wrapper.
    poll() belongs in the serialized supervisor loop; it never launches threads.
    Retire all original roles before close(), and close before history engines.
    """

    def __init__(self):
        self._pid = os.getpid()
        self._directory = self._peer_fd = self._peer_pid = self._listener = None
        self._role = None
        self._index = 0
        self._closed = self._fenced = False

    @classmethod
    def prepare(cls, pin, *, writer, store_id, attempt, journal_directory_fd, ready_sha256):
        owned = cls()
        try:
            require(os.getresuid() == (0,)*3 and os.getresgid() == (0,)*3
                    and type(attempt) is OwnedSingleCallBoundary and attempt.check()
                    and type(writer) is WitnessedHistoryEngine and writer._channel == "writer")
            owned._pin, _ = inputs(pin, store_id)
            require(writer._pin == owned._pin and writer._store == store_id)
            owned._writer, owned._store, owned._attempt = writer, store_id, attempt
            unit, invocation, pid = attempt.broker_binding()
            require(pid == owned._pid and recovery.is_digest(ready_sha256))
            owned.binding = HistoryBridgeBinding(unit=unit, invocation=invocation,
                coordinator_pid=pid, nonce=secrets.token_hex(32), ready_sha256=ready_sha256)
            require(invocation != "0"*32)
            owned._directory = os.dup(journal_directory_fd)
            owned._identity = _directory_identity(owned._directory)
            record = owned._capture("ready")
            require(recovery.digest(record) == ready_sha256)
            owned._previous = ready_sha256
            _parents()
            require(not ENDPOINT.exists() and not ENDPOINT.is_symlink())
            owned._listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            owned._listener.bind(str(ENDPOINT))  # Never unlink/rebind a stale entry.
            ENDPOINT.chmod(0o666)
            owned._socket_identity = _socket_identity(ENDPOINT.lstat())
            owned._listener.listen(1)
            owned._listener.setblocking(False)
            owned._check()
            return owned
        except BaseException as error:
            try:
                owned.close()
            except BaseException as cleanup:
                if isinstance(error, Exception) and not isinstance(cleanup, Exception):
                    raise
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _check(self):
        require(os.getpid() == self._pid and not self._closed and not self._fenced
                and self._attempt.check())
        require(_directory_identity(self._directory) == self._identity)
        _parents()
        require(_socket_identity(ENDPOINT.lstat()) == self._socket_identity)

    def _capture(self, phase):
        require(_directory_identity(self._directory) == self._identity)
        captured = capture_single_call_history(self._directory, owner_uid=RECEIPT_UID,
                                               pin=self._pin)
        item = recovery.retained_history(captured.record, recovery.digest(captured.record),
                                         self._pin)
        require(item.phase == phase)
        return captured.record

    def _member(self, role):
        require(role.receipt_member(self._peer_pid) is True)
        _alive(self._peer_fd, self._peer_pid)
        require(role.receipt_member(self._peer_pid) is True)

    def poll(self, receipt_role):
        """Nonblocking when idle, at most one two-second committed exchange.

        The connected kernel PID must occupy the sole original STARTed receipt
        leaf; retain its pidfd BEFORE reading. Later connections require that
        same live incarnation. Never use its numeric PID to signal/clean up.
        """
        require(os.getpid() == self._pid)
        connection = None
        try:
            self._check()
            if not select.select([self._listener], [], [], 0)[0]:
                return False
            connection, _ = self._listener.accept()
            end = monotonic() + IPC_SECONDS
            require(self._index < 2 and type(receipt_role) is OwnedSingleCallRole)
            pid = _peer(connection, RECEIPT_UID, self._peer_pid)
            if self._peer_fd is None:
                self._peer_pid = pid
                self._peer_fd = os.pidfd_open(pid, 0)  # Retain before subsequent validation.
                self._role = receipt_role
            require(receipt_role is self._role)
            self._member(receipt_role)
            phase = ("issued", "observed")[self._index]
            self._index += 1  # No retry after any partial/malformed exchange.
            message = _receive(connection, REQUEST, _Message, end)
            require(message.binding == self.binding and message.phase == phase
                    and message.pin_sha256 == recovery.digest(self._pin.canonical().encode()))
            record = self._capture(phase)  # Never trust record bytes supplied over IPC.
            require(message.record_sha256 == recovery.digest(record))
            self._member(receipt_role)
            self._check()
            _remaining(end)
            append_single_call_history(self._writer, self._pin, store_id=self._store,
                record=record, previous_sha256=self._previous)
            # Both SQL COMMIT and outside cursor confirmation precede ACK. A
            # late/unknown result holds allowance and is never automatically retried.
            self._previous = recovery.digest(record)
            self._check()
            self._member(receipt_role)
            _remaining(end)
            _send(connection, RESPONSE, message, end)
            _remaining(end)
            return True
        except BaseException as error:
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None
        finally:
            try:
                _release(connection, None)
            except BaseException:
                self._fenced = True
                raise

    def close(self):
        """Release originals after roles; never fence remote history or remove paths."""
        require(os.getpid() == self._pid)
        if self._closed:
            return False
        self._closed = self._fenced = True
        listener, self._listener = self._listener, None
        peer, self._peer_fd = self._peer_fd, None
        directory, self._directory = self._directory, None
        active = None
        for release in ([listener.close] if listener is not None else []) + [
                lambda fd=fd: os.close(fd) for fd in (peer, directory) if fd is not None]:
            try:
                release()
            except BaseException as error:
                if active is None or not isinstance(error, Exception):
                    active = error
        if active is not None:
            if not isinstance(active, Exception):
                raise active
            raise ValueError(ERROR) from None
        return False  # Handle release is neither remote denial nor process retirement.
