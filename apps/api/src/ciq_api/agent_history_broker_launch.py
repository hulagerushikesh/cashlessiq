"""Inactive lazy broker launch, original-child retirement BEFORE FD transfer.

Used only as the protected session's acquisition callback, AFTER its boundary.
The trusted issuer supplies one already issued capsule; this does not implement
issuance, approval, OS provenance or a production coordinator. It executes the
current isolated interpreter, whose installation/loader must be independently
accepted. No caller-selected command, path, environment or service discovery.
"""

import re
import select
import socket
import subprocess
import sys
import time
from contextlib import suppress
from threading import Lock

from ciq_api import agent_history_broker as broker
from ciq_api import agent_linux_seals as fcntl
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_broker_runner import _sealed
from ciq_api.agent_linux_abi import os, signal
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary

ERROR = "single_call_history_broker_launch_unavailable"
SECONDS = 4.0


def require(value):
    if not value:
        raise ValueError(ERROR)


def remaining(end):
    value = end - time.monotonic()
    require(value > 0)
    return value


def _public_binding(selected):
    fd = os.memfd_create("ciq-broker-binding", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        raw = canonical_json(selected).encode()
        require(0 < len(raw) <= broker.MAX_PACKET)
        os.fchmod(fd, 0o600)
        require(os.write(fd, raw) == len(raw))
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW
                    | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
        return fd
    except BaseException:
        os.close(fd)
        raise


class _Exchange:
    """Retain original handles immediately, including on partial launch failure."""

    def __init__(self, attempt):
        self.attempt, self.end = attempt, time.monotonic() + SECONDS
        self.process = self.pidfd = self.reply = None
        self.fds, self.sockets = set(), []

    def close_fd(self, fd):
        self.fds.remove(fd)  # Never retry a close against a recycled number.
        os.close(fd)

    def start(self, issue, pin_sha256, enrollment_sha256):
        require(type(self.attempt) is OwnedSingleCallBoundary)
        coordinates = self.attempt.broker_binding()
        require(self.attempt.broker_retired() is True)
        selected = broker.binding(pin_sha256, enrollment_sha256, *coordinates)
        # Independent trusted source, not request/backup/peer-selected issuance.
        source = issue(dict(selected))
        if type(source) is int and source >= 3:
            self.fds.add(source)  # Ownership on callback return, before validation.
        require(type(source) is int and source >= 3)
        _sealed(source, 16384)  # Metadata only; content consumed after retirement.
        require(self.attempt.broker_binding() == coordinates)
        remaining(self.end)
        config = _public_binding(selected)
        self.fds.add(config)
        client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.sockets.extend((client, server))
        for connection in self.sockets:
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        require(len(os.listdir("/proc/self/task")) == 1)
        require(signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL)
        remaining(self.end)
        # Popen can itself block; original PID 1 whole-attempt supervision is
        # acquired before this call. No preexec_fn, pipes or private command data.
        descriptors = (server.fileno(), config, source)
        self.process = subprocess.Popen((sys.executable, "-I", "-B", "-m",
            "ciq_api.agent_history_broker_runner", "--fds", *map(str, descriptors)),
            pass_fds=descriptors, close_fds=True, cwd="/", env={"LANG": "C.UTF-8"},
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.pidfd = os.pidfd_open(self.process.pid, 0)
        require(not os.get_inheritable(self.pidfd))
        # Single threaded, default SIGCHLD, no other children at entry. Verify
        # actual parentage too; never accept a recycled unrelated PID.
        status = broker.read_path(f"/proc/{self.process.pid}/status", 16384)
        require(re.findall(rb"^PPid:\s+(\d+)$", status, re.M) == [str(os.getpid()).encode()])
        self.sockets.remove(server)
        server.close()
        self.close_fd(config)
        self.close_fd(source)
        remaining(self.end)
        self.sockets.remove(client)  # acquire takes socket ownership on entry.
        self.reply = broker.acquire(client, peer_pidfd=self.pidfd, peer_pid=self.process.pid,
            attempt=self.attempt, pin_sha256=pin_sha256, enrollment_sha256=enrollment_sha256)
        remaining(self.end)

    def retire(self, success):
        if self.process is None:
            return
        if success:
            require(self.process.wait(timeout=remaining(self.end)) == 0)
            remaining(self.end)
        else:
            # Only the original pidfd may signal; never Popen.kill()/numeric PID.
            # Without a pidfd, bounded wait may prove exit; otherwise PID 1 must
            # retire the unit. Such uncertainty can never release a capsule.
            if self.process.poll() is None and self.pidfd is not None:
                with suppress(ProcessLookupError):
                    # Original exit may race signaling; still require wait/proof.
                    signal.pidfd_send_signal(self.pidfd, signal.SIGKILL)
            self.process.wait(timeout=1)
        require(self.process.returncode is not None)
        if self.pidfd is not None:
            poll = select.poll()
            poll.register(self.pidfd, select.POLLIN)
            events = poll.poll(0)
            allowed = select.POLLIN | select.POLLHUP
            require(len(events) == 1 and events[0][0] == self.pidfd
                    and events[0][1] & allowed and not events[0][1] & ~allowed)
        require(self.attempt.broker_retired() is True)
        if success:
            remaining(self.end)

    def finish(self, failure):
        def release(action):
            nonlocal failure
            try:
                action()
            except BaseException as error:
                if failure is None or (isinstance(failure, Exception)
                                       and not isinstance(error, Exception)):
                    failure = error
        # Normal exit must be confirmed before transfer. If waiting failed,
        # still try original-handle kill/reap; preserve the initial uncertainty.
        if failure is None:
            release(lambda: self.retire(True))
        if failure is not None:
            release(lambda: self.retire(False))
        for connection in self.sockets:
            release(connection.close)
        self.sockets.clear()
        for fd in tuple(self.fds):
            release(lambda fd=fd: self.close_fd(fd))
        if self.pidfd is not None:
            fd, self.pidfd = self.pidfd, None
            release(lambda: os.close(fd))
        if failure is None:
            release(lambda: remaining(self.end))
        if failure is not None:
            if self.reply is not None:
                fd, self.reply = self.reply, None
                release(lambda: os.close(fd))
            if not isinstance(failure, Exception):
                raise failure
            raise ValueError(ERROR) from None
        reply, self.reply = self.reply, None
        require(type(reply) is int and reply >= 3)
        return reply


class OwnedBrokerAcquisition:
    """Once-only trusted source + isolated exec + original-child retirement.

    Constructing this callback starts nothing. ProtectedSingleCallSession calls
    it lazily after acquiring its original boundary. Every returned valid source
    FD is owned, even on denial. No live process/socket/FD survives a successful
    call except the one transferred response. A failed retirement withholds it.
    """

    def __init__(self, issue):
        require(callable(issue))
        self._pid, self._issue, self._lock = os.getpid(), issue, Lock()

    def __call__(self, attempt, pin_sha256, enrollment_sha256):
        require(os.getpid() == self._pid)  # BEFORE inherited synchronization.
        with self._lock:
            issue, self._issue = self._issue, None
            require(issue is not None)
        exchange, failure = _Exchange(attempt), None
        try:
            broker._root()
            require(sys.flags.isolated and sys.dont_write_bytecode)
            exchange.start(issue, pin_sha256, enrollment_sha256)
        except BaseException as error:
            failure = error
        return exchange.finish(failure)

    def close(self):
        require(os.getpid() == self._pid)
        with self._lock:
            self._issue = None
