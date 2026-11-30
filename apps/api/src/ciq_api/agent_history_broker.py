"""Inactive one-shot Linux credential relay with mutually authenticated peers.

The trusted launcher owns the peer's original pidfd and connected socket, starts
it beneath the original attempt, and supplies an independently accepted binding.
This authenticates delivery, not approval, cloud issuance or release provenance.
No pathname socket, service discovery, credential refresh, retry or subprocess.
"""

import array
import json
import os
import re
import select
import socket
import struct
import sys
import time
from contextlib import suppress
from secrets import token_hex
from threading import Lock

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_witness import digest
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary, read_path

ERROR = "single_call_history_broker_unavailable"
SECONDS, MAX_PACKET = 2.0, 2048
REQUEST, RESPONSE = "single-call-broker-request-v1", "single-call-broker-response-v1"
ACCEPTED = "single-call-broker-accepted-v1"


def require(value):
    if not value:
        raise ValueError(ERROR)


def _root():
    require(sys.platform == "linux" and os.getresuid() == (0, 0, 0)
            and os.getresgid() == (0, 0, 0))


def _remaining(end):
    remaining = end - time.monotonic()
    require(remaining > 0)
    return remaining


def _socket(connection):
    require(type(connection) is socket.socket and connection.family == socket.AF_UNIX
            and connection.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) == socket.SOCK_SEQPACKET
            and not os.get_inheritable(connection.fileno()))
    connection.getpeername()  # Connected only, never bind/listen/connect here.
    # Enable BEFORE handoff/queuing. Enabling only at receive time can yield
    # anonymous queued credentials on Linux socketpairs.
    require(connection.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) == 1)


def peer_alive(pidfd, pid, unit):
    """Borrow the original pidfd; never signal, wait by PID or adopt a new peer."""
    require(type(pid) is int and pid > 1 and pid != os.getpid()
            and type(pidfd) is int and pidfd >= 3 and not os.get_inheritable(pidfd))
    require(re.fullmatch(r"ciq-single-attempt-[0-9a-f]{32}\.service", unit))
    info = read_path(f"/proc/self/fdinfo/{pidfd}")
    require(re.findall(rb"^Pid:\s+(\d+)$", info, re.M) == [str(pid).encode()])
    poll = select.poll()
    poll.register(pidfd, select.POLLIN)
    require(not poll.poll(0))
    # The sender cannot be an unsupervised service outside this invocation.
    require(read_path(f"/proc/{pid}/cgroup") ==
            f"0::/system.slice/{unit}/coordinator\n".encode())
    require(not poll.poll(0))


def binding(pin_sha256, enrollment_sha256, unit, invocation, coordinator_pid):
    digest(pin_sha256)
    digest(enrollment_sha256)
    require(type(unit) is str and re.fullmatch(
        r"ciq-single-attempt-[0-9a-f]{32}\.service", unit))
    require(type(invocation) is str and re.fullmatch(r"[0-9a-f]{32}", invocation)
            and invocation != "0"*32 and type(coordinator_pid) is int and coordinator_pid > 1)
    return {"pin_sha256": pin_sha256, "enrollment_sha256": enrollment_sha256,
            "unit": unit, "invocation": invocation, "coordinator_pid": coordinator_pid,
            "activation": "disabled", "dispatch_allowed": False}


def _parse(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result)
            result[key] = value
        return result
    doc = json.loads(raw, object_pairs_hook=pairs)
    require(type(doc) is dict and canonical_json(doc).encode() == raw)
    return doc


def _receive(connection, *, peer_pid, wanted, descriptor, end):
    fds = []
    try:
        connection.settimeout(_remaining(end))
        raw, ancillary, flags, _ = connection.recvmsg(MAX_PACKET+1,
            socket.CMSG_SPACE(12) + socket.CMSG_SPACE(4*16), socket.MSG_CMSG_CLOEXEC)
        credentials, unexpected = [], False
        # Collect ALL delivered descriptors before rejecting malformed packets.
        # Kernel closes descriptors truncated out of the control buffer.
        for level, kind, data in ancillary:
            if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                values = array.array("i")
                values.frombytes(data[:len(data) - len(data) % values.itemsize])
                fds.extend(values)
                unexpected |= len(data) % values.itemsize != 0
            elif level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS:
                credentials.append(data)
            else:
                unexpected = True
        allowed = socket.MSG_CMSG_CLOEXEC | getattr(socket, "MSG_EOR", 0)
        require(not flags & ~allowed and not unexpected and 0 < len(raw) <= MAX_PACKET
                and credentials == [struct.pack("3i", peer_pid, 0, 0)]
                and len(fds) == int(descriptor))
        doc = _parse(raw)
        require(wanted is None or canonical_json(doc) == canonical_json(wanted))
        _remaining(end)
        result = fds.pop() if descriptor else doc
        return result
    finally:
        for fd in fds:
            with suppress(OSError):
                os.close(fd)


def _send(connection, doc, end, descriptor=None):
    raw = canonical_json(doc).encode()
    require(0 < len(raw) <= MAX_PACKET)
    connection.settimeout(_remaining(end))
    controls = [] if descriptor is None else [
        (socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [descriptor]))]
    require(connection.sendmsg([raw], controls) == len(raw))
    _remaining(end)


def _cleanup(connection, fd):
    active, failure = sys.exception(), None
    for release in ([lambda: os.close(fd)] if type(fd) is int and fd >= 3 else []) + (
            [connection.close] if type(connection) is socket.socket else []):
        try:
            release()
        except BaseException as error:
            if failure is None or not isinstance(error, Exception):
                failure = error
    if active is not None and not isinstance(active, Exception):
        return  # Preserve original cancellation after attempting every release.
    if failure is not None:
        if not isinstance(failure, Exception):
            raise failure
        raise ValueError(ERROR) from None


def acquire(connection, *, peer_pidfd, peer_pid, attempt, pin_sha256, enrollment_sha256):
    """Take ownership of the socket, borrow pidfd, transfer ONE response FD.

    Caller retains cleanup ownership of the broker process/pidfd. The returned
    FD still requires SealedHistoryCredentials.receive; delivery is not admission.
    Every uncertainty consumes this socket. Never reconnect or resend a request.
    """
    fd = None
    try:
        _root()
        require(type(connection) is socket.socket)
        end = time.monotonic() + SECONDS
        require(type(attempt) is OwnedSingleCallBoundary)
        coordinates = attempt.broker_binding()
        selected = binding(pin_sha256, enrollment_sha256, *coordinates)
        _socket(connection)
        peer_alive(peer_pidfd, peer_pid, selected["unit"])
        nonce = token_hex(32)
        _send(connection, selected | {"protocol": REQUEST, "nonce": nonce}, end)
        fd = _receive(connection, peer_pid=peer_pid,
            wanted=selected | {"protocol": RESPONSE, "nonce": nonce},
            descriptor=True, end=end)
        peer_alive(peer_pidfd, peer_pid, selected["unit"])
        require(attempt.broker_binding() == coordinates)
        # Keep the authenticated original peer alive through validation.
        # This ACK is delivery only, never a cloud/SQL/dispatch permit.
        _send(connection, selected | {"protocol": ACCEPTED, "nonce": nonce}, end)
        _remaining(end)
        _cleanup(connection, None)  # Close BEFORE transferring the response FD.
        connection = None
        result, fd = fd, None
        return result
    except Exception:
        raise ValueError(ERROR) from None
    finally:
        _cleanup(connection, fd)


def serve_once(connection, *, peer_pidfd, selected, check, deliver):
    """One supervised root peer; authenticate BEFORE invoking private delivery.

    selected/check/deliver are protected implementation, never client approval.
    deliver transfers one owned FD even if sending fails; no automatic issuance
    or retry. Both peers remain in the original coordinator leaf. A trusted
    launcher must separately retire this process; socket close is not that proof.
    """
    fd = None
    try:
        _root()
        require(type(connection) is socket.socket)
        end = time.monotonic() + SECONDS
        require(type(selected) is dict and canonical_json(selected) == canonical_json(binding(
            selected["pin_sha256"], selected["enrollment_sha256"], selected["unit"],
            selected["invocation"], selected["coordinator_pid"]))
            and callable(check) and callable(deliver) and check() is True)
        _socket(connection)
        peer_alive(peer_pidfd, selected["coordinator_pid"], selected["unit"])
        request = _receive(connection, peer_pid=selected["coordinator_pid"],
            wanted=None, descriptor=False, end=end)
        nonce = request.get("nonce")
        digest(nonce)
        require(canonical_json(request) == canonical_json(
            selected | {"protocol": REQUEST, "nonce": nonce}))
        require(check() is True)
        fd = deliver()  # Independently accepted source, only after peer authentication.
        require(type(fd) is int and fd >= 3 and not os.get_inheritable(fd))
        peer_alive(peer_pidfd, selected["coordinator_pid"], selected["unit"])
        require(check() is True)
        _send(connection, selected | {"protocol": RESPONSE, "nonce": nonce}, end, fd)
        _receive(connection, peer_pid=selected["coordinator_pid"],
            wanted=selected | {"protocol": ACCEPTED, "nonce": nonce},
            descriptor=False, end=end)
    except Exception:
        raise ValueError(ERROR) from None
    finally:
        _cleanup(connection, fd)


class BrokerDelivery:
    """Once-only callback for ProtectedSingleCallSession, owning the socket only.

    Construct only from the trusted launcher's original handles. The launcher
    retains broker process/pidfd cleanup ownership; close is not process retirement.
    No use of an inherited copy, reconnect, second acquisition or token refresh.
    """

    def __init__(self, connection, *, peer_pidfd, peer_pid):
        self._pid = os.getpid()
        self._connection, self._pidfd, self._peer = connection, peer_pidfd, peer_pid
        self._lock = Lock()

    def __call__(self, attempt, pin_sha256, enrollment_sha256):
        require(os.getpid() == self._pid)
        with self._lock:
            connection, self._connection = self._connection, None
            require(connection is not None)
        return acquire(connection, peer_pidfd=self._pidfd, peer_pid=self._peer,
            attempt=attempt, pin_sha256=pin_sha256, enrollment_sha256=enrollment_sha256)

    def close(self):
        require(os.getpid() == self._pid)
        with self._lock:
            connection, self._connection = self._connection, None
        _cleanup(connection, None)
