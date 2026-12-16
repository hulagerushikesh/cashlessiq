"""One original root operator socket; two challenged sealed-memory handoffs.

No credential paths, environment discovery, retries, reconnect or credential
cache. Both processes must have their own original externally bounded unit.
Root peer identity authenticates custody, not owner consent or OS provenance.
"""

import array
import hashlib
import json
import select
import socket
import stat
import struct
import sys
from pathlib import Path

from pydantic import SecretStr

from ciq_api import agent_linux_seals as fcntl
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_issuer import _publish
from ciq_api.agent_history_live_backend import DelegatedCredentialBootstrap
from ciq_api.agent_installed_enrollment import identity
from ciq_api.agent_linux_abi import os
from ciq_api.agent_private_file import unique
from ciq_api.agent_single_call_boundary import POLICY, manager, read_path

ERROR = "single_call_installed_handoff_unavailable"
DIRECTORY = Path("/run/cashlessiq-agent")
SOCKET = DIRECTORY / "operator.sock"
MAXIMUM = 16384
SEALS = (
    fcntl.F_SEAL_SEAL | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_GROW | fcntl.F_SEAL_WRITE
    if sys.platform == "linux"
    else 15
)


def require(value):
    if not value:
        raise ValueError(ERROR)


def canonical(document):
    return canonical_json(document).encode()


def read_sealed(fd):
    """Own the received original descriptor on entry; always close it once."""
    try:
        info = os.fstat(fd)
        require(
            fd >= 3
            and stat.S_ISREG(info.st_mode)
            and info.st_uid == info.st_gid == 0
            and info.st_nlink == 0
            and stat.S_IMODE(info.st_mode) == 0o600
            and not os.get_inheritable(fd)
            and 0 < info.st_size <= MAXIMUM
            and fcntl.fcntl(fd, fcntl.F_GET_SEALS) == SEALS
        )
        raw = os.pread(fd, MAXIMUM + 1, 0)
        require(len(raw) == info.st_size and identity(os.fstat(fd)) == identity(info))
        doc = json.loads(raw, object_pairs_hook=unique)
        require(type(doc) is dict and canonical(doc) == raw)
        return doc
    finally:
        interrupted = sys.exception()
        try:
            os.close(fd)
        except BaseException:
            if interrupted is not None and not isinstance(interrupted, Exception):
                raise interrupted from None
            raise


def peer(sock):
    require(sock.family == socket.AF_UNIX and sock.type == socket.SOCK_SEQPACKET)
    pid, uid, gid = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    require(pid > 1 and uid == gid == 0 and pid != os.getpid())
    return pid


class InstalledHandoff:
    def __init__(self):
        self._pid, self._socket, self._pidfd = os.getpid(), None, None
        self._used, self._closed = set(), False

    def connect(self, attempt, operator):
        require(not self._closed and self._socket is None and attempt.check())
        parent = DIRECTORY.lstat()
        named = SOCKET.lstat()
        require(
            stat.S_ISDIR(parent.st_mode)
            and parent.st_uid == parent.st_gid == 0
            and stat.S_IMODE(parent.st_mode) == 0o700
            and stat.S_ISSOCK(named.st_mode)
            and named.st_uid == named.st_gid == 0
            and stat.S_IMODE(named.st_mode) == 0o600
        )
        self._attempt, self._operator = attempt, dict(operator)
        self._socket = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
        self._socket.settimeout(2)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        self._socket.connect(str(SOCKET))
        self._peer = peer(self._socket)
        self._pidfd = os.pidfd_open(self._peer, 0)
        # Linux can update socket access time during connect. Compare the
        # original path identities and mutation times, excluding access time.
        require(identity(DIRECTORY.lstat()) == identity(parent)
                and identity(SOCKET.lstat()) == identity(named))
        self.check()
        return self

    def check(self):
        require(
            os.getpid() == self._pid
            and not self._closed
            and self._attempt.check()
            and peer(self._socket) == self._peer
        )
        poll = select.poll()
        poll.register(self._pidfd, select.POLLIN)
        require(not poll.poll(0))
        unit = self._operator["unit"]
        require(
            read_path(f"/proc/{self._peer}/cgroup") == ("0::/system.slice/" + unit + "\n").encode()
        )
        doc = manager(unit)
        require(
            all(doc[k] == v for k, v in POLICY.items())
            and doc["MainPID"] == str(self._peer)
            and doc["Id"] == unit
            and doc["ControlGroup"] == "/system.slice/" + unit
            and doc["InvocationID"] == self._operator["invocation_id"]
            and unit != self._attempt.broker_binding()[0]
        )

    def exchange(self, phase, challenge):
        require(os.getpid() == self._pid and phase not in self._used)
        self._used.add(phase)  # Consume BEFORE any I/O/failure.
        fds = []
        try:
            self.check()
            request = {
                "protocol": "ciq-installed-handoff-v1",
                "phase": phase,
                "challenge": challenge,
            }
            raw = canonical(request)
            require(self._socket.send(raw) == len(raw))
            data, ancillary, flags, _ = self._socket.recvmsg(
                1024, socket.CMSG_SPACE(4 * 16) + socket.CMSG_SPACE(12), socket.MSG_CMSG_CLOEXEC
            )
            credentials, unknown = [], False
            # Collect ALL delivered handles before validating any ancillary item.
            for level, kind, payload in ancillary:
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    values = array.array("i")
                    values.frombytes(payload[: len(payload) - len(payload) % values.itemsize])
                    fds.extend(values)
                    unknown = unknown or len(payload) % values.itemsize != 0
                elif level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS:
                    credentials.append(payload)
                else:
                    unknown = True
            require(
                not flags & ~(socket.MSG_CMSG_CLOEXEC | getattr(socket, "MSG_EOR", 0))
                and not unknown
                and len(fds) == 1
                and credentials == [struct.pack("3i", self._peer, 0, 0)]
                and data
                == canonical(
                    {
                        "protocol": "ciq-installed-handoff-v1",
                        "request_sha256": hashlib.sha256(raw).hexdigest(),
                    }
                )
            )
            fd = fds.pop()
            doc = read_sealed(fd)
            self.check()
            return doc
        except BaseException as error:
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None
        finally:
            interrupted = sys.exception()
            cleanup_error = None
            for fd in fds:
                try:
                    os.close(fd)
                except BaseException as error:
                    if cleanup_error is None or not isinstance(error, Exception):
                        cleanup_error = error
            if interrupted is not None and not isinstance(interrupted, Exception):
                raise interrupted from None
            if cleanup_error is not None:
                if not isinstance(cleanup_error, Exception):
                    raise cleanup_error
                raise ValueError(ERROR) from None

    def credentials(self, request):
        doc = self.exchange("credentials", request.document())
        require(
            set(doc) == {"request_sha256", "expires_at", "passwords", "delegation_token"}
            and doc["request_sha256"] == request.sha256
            and type(doc["passwords"]) is list
            and len(doc["passwords"]) == 3
            and all(type(p) is str for p in doc["passwords"])
            and type(doc["delegation_token"]) is str
        )
        return DelegatedCredentialBootstrap(
            doc["request_sha256"],
            doc["expires_at"],
            tuple(SecretStr(p) for p in doc["passwords"]),
            SecretStr(doc["delegation_token"]),
        )

    def close(self):
        require(os.getpid() == self._pid)
        if self._closed:
            return False
        self._closed = True
        sock, pidfd, self._socket, self._pidfd = self._socket, self._pidfd, None, None
        errors = []
        for close in ([sock.close] if sock is not None else []) + (
            [lambda: os.close(pidfd)] if pidfd is not None else []
        ):
            try:
                close()
            except BaseException as error:
                errors.append(error)
        if errors:
            raise next((e for e in errors if not isinstance(e, Exception)), ValueError(ERROR))
        return False  # Original PID 1 retires the independently bounded peer.


def send_handoff(sock, request, document):
    """Operator-side publication; never persist/log credential JSON."""
    raw = canonical(request)
    fd = _publish(canonical(document))
    try:
        reply = canonical(
            {
                "protocol": "ciq-installed-handoff-v1",
                "request_sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
        require(
            sock.sendmsg([reply], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd]))])
            == len(reply)
        )
    finally:
        os.close(fd)
