"""Inactive whole-attempt systemd boundary, never consent or a service installer.

Acquire FIRST inside a fresh protected Type=exec unit. PID 1 remains outside it.
All allocation inherits the coordinator leaf; role groups are its siblings INSIDE
that original unit. No role may migrate outside it. A trusted root launcher and
exclusive cgroup/manager custody remain prerequisites. Calls are serialized.
"""

import os
import re
import stat
import subprocess
import sys
from contextlib import suppress

from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_single_call_cgroup import DIRECTORY, READ, kernel_file, open_parent

ERROR = "single_call_boundary_unavailable"
PREFIX = "ciq-single-attempt-"
# Startup + running + stop allowances total at most 45 s, excluding an unavailable
# kernel/manager. No notify extension, automatic retry or application timer.
POLICY = {
    "Type": "exec", "ExitType": "main", "Restart": "no", "RemainAfterExit": "no",
    "KillMode": "control-group", "KillSignal": "9", "FinalKillSignal": "9",
    "SendSIGKILL": "yes", "TimeoutStartUSec": "5s", "TimeoutStopUSec": "2s",
    "TimeoutStartFailureMode": "kill", "TimeoutStopFailureMode": "kill",
    "RuntimeMaxUSec": "38s", "RuntimeRandomizedExtraUSec": "0",
    "NotifyAccess": "none", "Delegate": "yes", "User": "root", "Group": "root",
    "Slice": "system.slice", "ExecCondition": "", "ExecStartPre": "", "ExecStartPost": "",
    "ExecStop": "", "ExecStopPost": "", "ExecReload": "", "NRestarts": "0",
    "ActiveState": "active", "SubState": "running",
}
DYNAMIC = {"Id", "MainPID", "ControlGroup", "InvocationID"}
COMMANDS = tuple(sorted(key for key in POLICY if key.startswith("Exec")))
CONTROLLERS = {b"cpu", b"memory", b"pids"}


def require(value):
    if not value:
        raise ValueError(ERROR)


def read_path(path, maximum=4096):
    fd = os.open(path, READ)
    try:
        raw = os.read(fd, maximum + 1)
        require(len(raw) <= maximum)
        return raw
    finally:
        os.close(fd)


def membership():
    raw = read_path("/proc/self/cgroup")
    require(raw.startswith(b"0::/") and raw.endswith(b"\n") and raw.count(b"\n") == 1)
    return raw[3:-1].decode("ascii")


def manager(unit):
    # Empty Exec arrays are omitted by systemctl even with --all. Never infer
    # absence from missing output: require typed, explicitly empty D-Bus arrays.
    scalars = (set(POLICY) - set(COMMANDS)) | DYNAMIC
    result = subprocess.run(
        ("/usr/bin/systemctl", "show", "--no-pager", "--all",
         "--property=" + ",".join(sorted(scalars)), unit),
        stdin=subprocess.DEVNULL, capture_output=True, cwd="/",
        env={"LANG": "C.UTF-8", "LC_ALL": "C"}, timeout=2, check=False)
    require(result.returncode == 0 and not result.stderr and len(result.stdout) <= 16384)
    lines = [line.split("=", 1) for line in result.stdout.decode("ascii").splitlines()]
    require(all(len(line) == 2 for line in lines))
    answer = dict(lines)
    require(len(answer) == len(lines) and set(answer) == scalars)
    require(re.fullmatch(r"ciq-single-attempt-[0-9a-f]{32}\.service", unit))
    object_name = "".join(c if c.isascii() and c.isalnum() else f"_{ord(c):02x}" for c in unit)
    result = subprocess.run(
        ("/usr/bin/busctl", "--system", "--no-pager", "--timeout=2s", "get-property",
         "org.freedesktop.systemd1", "/org/freedesktop/systemd1/unit/" + object_name,
         "org.freedesktop.systemd1.Service", *COMMANDS),
        stdin=subprocess.DEVNULL, capture_output=True, cwd="/",
        env={"LANG": "C.UTF-8", "LC_ALL": "C"}, timeout=2, check=False)
    require(result.returncode == 0 and not result.stderr and len(result.stdout) <= 4096)
    require(result.stdout.splitlines() == [b"a(sasbttttuii) 0"] * len(COMMANDS))
    answer.update(dict.fromkeys(COMMANDS, ""))
    return answer


class OwnedSingleCallBoundary:
    """Original service invocation and kernel directory, acquired once in its main.

    No input path/unit/PID, enrollment, service start or consent is accepted.
    close only releases handles: PID 1 owns recursive retirement even if this
    process hangs/dies before allocation or pidfd handoff. Never use a new object
    or matching restored files as replacement authority. No live-memory cloning.
    """

    def __init__(self):
        self._pid = os.getpid()
        self._parent = self._unit = self._coordinator = None
        self._parent_identity = self._unit_identity = self._coordinator_identity = None
        self._name = self._path = self._invocation = None
        self._ready = self._fenced = self._closed = False

    @classmethod
    def acquire(cls):
        owned = cls()
        try:
            require(sys.platform == "linux" and os.getresuid() == (0, 0, 0)
                    and os.getresgid() == (0, 0, 0))
            require(read_path("/proc/1/comm") == b"systemd\n")
            path = membership()
            require(re.fullmatch(r"/system\.slice/ciq-single-attempt-[0-9a-f]{32}\.service", path))
            owned._path, owned._name = path, path.rsplit("/", 1)[1]
            owned._manager(initial=True)
            # One single-threaded main; no allocator/authority/private reads have
            # occurred. Never move a foreign PID or enable shared ancestors.
            require(len(os.listdir("/proc/self/task")) == 1)
            owned._parent = open_parent()
            owned._parent_identity = kernel_file(owned._parent, directory=True)
            owned._unit = os.open(owned._name, DIRECTORY, dir_fd=owned._parent)
            owned._unit_identity = kernel_file(owned._unit, directory=True)
            require(owned._read("cgroup.procs") == f"{owned._pid}\n".encode()
                    and owned._read("cgroup.type") == b"domain\n")
            require(set(owned._read("cgroup.controllers").split()) >= CONTROLLERS)
            require(not any(stat.S_ISDIR(os.stat(name, dir_fd=owned._unit,
                                                 follow_symlinks=False).st_mode)
                            for name in os.listdir(owned._unit)))
            os.mkdir("coordinator", mode=0o755, dir_fd=owned._unit)  # Exclusive; no adoption.
            owned._coordinator = os.open("coordinator", DIRECTORY, dir_fd=owned._unit)
            owned._coordinator_identity = kernel_file(owned._coordinator, directory=True)
            owned._write("cgroup.procs", b"0\n", fd=owned._coordinator)
            require(membership() == path + "/coordinator" and owned._read("cgroup.procs") == b"")
            # Only the original empty delegated unit root changes controller policy.
            owned._write("cgroup.subtree_control", b"+cpu +memory +pids\n")
            require(set(owned._read("cgroup.subtree_control").split()) >= CONTROLLERS)
            owned._ready = True
            require(owned.check())
            return owned
        except BaseException as error:
            owned.close()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _read(self, name, *, fd=None):
        control = os.open(name, READ, dir_fd=self._unit if fd is None else fd)
        try:
            kernel_file(control)
            raw = os.read(control, 4097)
            require(len(raw) <= 4096)
            return raw
        finally:
            os.close(control)

    def _write(self, name, raw, *, fd=None):
        control = os.open(name, os.O_WRONLY | os.O_NOFOLLOW | os.O_CLOEXEC,
                          dir_fd=self._unit if fd is None else fd)
        try:
            kernel_file(control)
            require(os.write(control, raw) == len(raw))
        finally:
            os.close(control)

    def _manager(self, *, initial=False):
        answer = manager(self._name)
        require(all(answer[key] == value for key, value in POLICY.items()))
        require(answer["Id"] == self._name and answer["ControlGroup"] == self._path
                and answer["MainPID"] == str(self._pid)
                and re.fullmatch(r"[0-9a-f]{32}", answer["InvocationID"])
                and answer["InvocationID"] != "0" * 32)
        if initial:
            self._invocation = answer["InvocationID"]
        else:
            require(answer["InvocationID"] == self._invocation)

    def verify_parent(self, fd, identity):
        # Cleanup can still use the original directory after admission is fenced.
        # It never uses a replacement pathname/unit/PID to discover or kill work.
        require(self._pid == os.getpid() and not self._closed)
        require(kernel_file(self._parent, directory=True) == self._parent_identity
                and kernel_file(self._unit, directory=True) == self._unit_identity
                and kernel_file(fd, directory=True) == identity == self._unit_identity)
        current = os.stat("/sys/fs/cgroup/system.slice", follow_symlinks=False)
        require(stat.S_ISDIR(current.st_mode)
                and (current.st_dev, current.st_ino) == self._parent_identity)
        current = os.stat(self._name, dir_fd=self._parent, follow_symlinks=False)
        require(stat.S_ISDIR(current.st_mode)
                and (current.st_dev, current.st_ino) == self._unit_identity)

    def check(self):
        if self._fenced or self._closed:
            return False
        try:
            require(self._ready and self._pid == os.getpid())
            self.verify_parent(self._unit, self._unit_identity)
            require(kernel_file(self._coordinator, directory=True) == self._coordinator_identity)
            current = os.stat("coordinator", dir_fd=self._unit, follow_symlinks=False)
            require(stat.S_ISDIR(current.st_mode)
                    and (current.st_dev, current.st_ino) == self._coordinator_identity)
            require(membership() == self._path + "/coordinator"
                    and self._read("cgroup.procs") == b""
                    and set(self._read("cgroup.subtree_control").split()) >= CONTROLLERS)
            self._manager()  # Fresh effective manager policy and original InvocationID.
            return True
        except BaseException as error:
            remember_refusal(error)
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            return False

    def duplicate_parent(self):
        require(self.check())
        fd = os.dup(self._unit)
        try:
            require(not os.get_inheritable(fd))
            self.verify_parent(fd, kernel_file(fd, directory=True))
            return fd
        except BaseException:
            os.close(fd)
            raise

    def broker_binding(self):
        """Fresh original identity for a one-shot, supervised credential peer.

        Public coordinates are not consent. The broker must independently select
        the accepted pin/enrollment, authenticate this PID and remain inside this
        original unit. Never recover these coordinates from a product backup.
        """
        require(self.check())
        return self._name, self._invocation, self._pid

    def broker_retired(self):
        """Before role allocation, only the original coordinator may remain.

        The caller separately reaps the original child and checks its pidfd.
        Never discover, adopt or signal a PID read from this retained cgroup.
        """
        require(self.check())
        require(self._read("cgroup.procs", fd=self._coordinator) == f"{self._pid}\n".encode())
        return True

    def close(self):
        require(self._pid == os.getpid())  # BEFORE touching inherited handles.
        if self._closed:
            return False
        self._fenced = self._closed = True
        for name in ("_coordinator", "_unit", "_parent"):
            fd = getattr(self, name)
            setattr(self, name, None)
            if fd is not None:
                with suppress(OSError):
                    os.close(fd)
        return False  # Descriptor release is NOT whole-attempt cleanup evidence.
