"""Fixed native allocation beneath the original externally supervised unit.

Only trusted in-process role handoffs are accepted. The role already owns its
gate, cgroup and output before this adapter runs; its kernel-authenticated pidfd
owns observation and retirement. Allocation never grants START or consent.
"""

import fcntl
import os
import signal
import stat
import subprocess
import sys
from threading import Lock

from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from ciq_api.agent_single_call_cgroup import DIRECTORY, kernel_file
from ciq_api.agent_single_call_role import BINARY, NativeInvocation
from ciq_api.agent_single_call_supervisor import ROLES

ERROR = "single_call_allocator_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


class _RoleProcess(subprocess.Popen):
    def __del__(self):
        # Popen's default destructor polls by numeric PID and can register an
        # active child for a later unrelated Popen to reap. The original role
        # gate alone receives/authenticates/collects this waiter's pidfd. Even a
        # lost construction ACK must leave retirement to that owner and PID 1;
        # never adopt a PID, synthesize returncode or queue a second reaper.
        pass


class SupervisedNativeAllocator:
    """Once per role, ordered, fixed exec; original unit covers blocked Popen.

    prepare() borrows an already acquired boundary, never creates one. The
    allocator borrows all invocation descriptors: allocation_finished() in the
    role's caller still releases the handoff in finally, including lost ACKs.
    No process/socket/pipe handle is returned or discovered from numeric PIDs.
    close() fences only; it does not kill, reap, prove cleanup or close boundary.
    Trusted coordinator code must exclude competing child reapers. Popen keeps
    its own failed-exec housekeeping; after a returned launch, no Popen poll,
    wait, destructor reaper or synthesized returncode may collect the waiter.
    """

    def __init__(self):
        self._pid, self._attempt = os.getpid(), None
        self._next, self._closed, self._fenced = 0, False, False
        self._lock = Lock()

    @classmethod
    def prepare(cls, attempt):
        owned = cls()
        try:
            require(type(attempt) is OwnedSingleCallBoundary)
            owned._attempt = attempt
            owned._check()
            return owned
        except BaseException as error:
            owned.close()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _check(self):
        require(os.getpid() == self._pid and not self._closed and not self._fenced
                and sys.platform == "linux" and os.getresuid() == (0, 0, 0)
                and os.getresgid() == (0, 0, 0)
                and signal.getsignal(signal.SIGCHLD) == signal.SIG_DFL
                and self._attempt is not None and self._attempt.check())

    def _handoff(self, role, invocation):
        require(type(invocation) is NativeInvocation
                and type(invocation.pass_fds) is tuple and len(invocation.pass_fds) == 2)
        descriptors = (*invocation.pass_fds, invocation.stdout, invocation.stderr)
        require(all(type(fd) is int and fd >= 3 for fd in descriptors)
                and len(set(descriptors)) == 4
                and type(invocation.argv) is tuple
                and invocation.argv == (BINARY, role, *map(str, invocation.pass_fds)))
        identities = []
        for fd in descriptors:
            require(not os.get_inheritable(fd))
            info = os.fstat(fd)
            identities.append((info.st_dev, info.st_ino, info.st_mode))
        group = invocation.pass_fds[0]
        kernel_file(group, directory=True)
        parent = os.open("..", DIRECTORY, dir_fd=group)
        try:
            self._attempt.verify_parent(parent, kernel_file(parent, directory=True))
        finally:
            os.close(parent)
        require(stat.S_ISSOCK(identities[1][2]))
        for fd, identity in zip(descriptors[2:], identities[2:], strict=True):
            require(stat.S_ISFIFO(identity[2]) and os.get_blocking(fd)
                    and fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_WRONLY)
        require(identities[2][:2] != identities[3][:2])
        return identities

    def allocate(self, role, invocation):
        require(os.getpid() == self._pid)  # BEFORE inherited synchronization.
        with self._lock:
            try:
                self._check()
                require(type(role) is str and self._next < len(ROLES)
                        and role == ROLES[self._next])
                self._next += 1  # Consume BEFORE validation/allocation; never retry.
                identities = self._handoff(role, invocation)
                # No shell, preexec, path/command discovery, inherited environment,
                # credential FD, stream capture, PID wait or numeric signaling.
                _RoleProcess(invocation.argv, pass_fds=invocation.pass_fds,
                    close_fds=True, cwd="/", env={"LANG": "C.UTF-8"},
                    stdin=subprocess.DEVNULL, stdout=invocation.stdout,
                    stderr=invocation.stderr, start_new_session=True)
                self._check()
                require(self._handoff(role, invocation) == identities)
                return True  # Allocation ACK only; role authenticates native START.
            except BaseException as error:
                self._fenced = True
                if not isinstance(error, Exception):
                    raise
                raise ValueError(ERROR) from None

    def close(self):
        require(os.getpid() == self._pid)
        with self._lock:
            self._closed = self._fenced = True
            self._attempt = None  # Borrowed, never close it here.
        return False  # No independent cleanup claim.
