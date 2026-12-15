"""Fixed supervised allocation, no real processes, kernel or credentials."""

import os
import stat
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ciq_api import agent_single_call_allocator as m
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from ciq_api.agent_single_call_role import BINARY, NativeInvocation


@pytest.fixture
def setup(monkeypatch):
    s = SimpleNamespace(closed=[], inheritable=set(), fault=None, checks=0)
    s.attempt = OwnedSingleCallBoundary()
    def check():
        s.checks += 1
        return s.fault != "boundary" and not (s.fault == "post-boundary" and s.spawn.called)
    s.attempt.check = Mock(side_effect=check)
    s.attempt.verify_parent = Mock()
    s.os = SimpleNamespace(**{name: getattr(os, name) for name in (
        "O_ACCMODE", "O_WRONLY", "getpid")})
    s.os.getresuid = s.os.getresgid = lambda: (0, 0, 0)
    s.os.open = Mock(return_value=90)
    s.os.close = Mock(side_effect=s.closed.append)
    s.os.get_blocking = lambda fd: s.fault != "nonblocking"
    s.os.get_inheritable = lambda fd: fd in s.inheritable
    modes = {40: stat.S_IFDIR, 41: stat.S_IFSOCK, 42: stat.S_IFIFO, 43: stat.S_IFIFO}
    def info(fd):
        return SimpleNamespace(st_dev=1, st_ino=fd+(100 if s.fault == "recycled"
                                                    and s.spawn.called else 0),
            st_mode=(stat.S_IFREG if s.fault == "regular" and fd == 42 else modes[fd]))
    s.os.fstat = Mock(side_effect=info)
    s.fcntl = Mock(return_value=os.O_WRONLY)
    s.spawn = Mock()
    monkeypatch.setattr(m, "os", s.os)
    monkeypatch.setattr(m, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(m.signal, "getsignal", lambda _: m.signal.SIG_DFL)
    monkeypatch.setattr(m.fcntl, "fcntl", s.fcntl)
    monkeypatch.setattr(m, "kernel_file", Mock(side_effect=lambda fd, **kw: (1, fd)))
    monkeypatch.setattr(m, "_RoleProcess", s.spawn)
    s.invocation = lambda role: NativeInvocation(
        (BINARY, role, "40", "41"), (40, 41), 42, 43)
    s.owner = m.SupervisedNativeAllocator.prepare(s.attempt)
    return s


def test_fixed_ordered_handoff_does_not_take_descriptor_or_reaping_ownership(setup):
    s = setup
    assert not s.spawn.called
    for role in m.ROLES:
        assert s.owner.allocate(role, s.invocation(role)) is True
        assert s.spawn.call_args.args == ((BINARY, role, "40", "41"),)
        assert s.spawn.call_args.kwargs == dict(pass_fds=(40, 41), close_fds=True,
            cwd="/", env={"LANG": "C.UTF-8"}, stdin=-3, stdout=42, stderr=43,
            start_new_session=True)
    assert s.closed == [90]*6  # Only temporary parent inspection descriptors.
    assert s.attempt.verify_parent.call_args.args == (90, (1, 90))
    assert not s.spawn.return_value.mock_calls  # No numeric PID/process methods.
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        s.owner.allocate("receipt", s.invocation("receipt"))
    assert s.spawn.call_count == 3
    assert s.owner.close() is False and s.owner.close() is False
    assert s.attempt._closed is False


@pytest.mark.parametrize("change", [
    {"argv": ("/tmp/unaccepted", "receipt", "40", "41")},
    {"argv": (BINARY, "provider", "40", "41")},
    {"argv": (BINARY, "receipt", "40", "41", "PRIVATE")},
    {"argv": [BINARY, "receipt", "40", "41"]},
    {"pass_fds": (40, 41, 44)}, {"pass_fds": [40, 41]},
    {"stdout": True}, {"stderr": 2}, {"stdout": 41}, {"stderr": 42},
])
def test_untrusted_shape_or_command_never_launches_and_consumes_attempt(setup, change):
    s = setup
    invocation = replace(s.invocation("receipt"), **change)
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        s.owner.allocate("receipt", invocation)
    with pytest.raises(ValueError):
        s.owner.allocate("receipt", s.invocation("receipt"))
    assert not s.spawn.called
    assert all(fd == 90 for fd in s.closed)


@pytest.mark.parametrize("fault", ["boundary", "post-boundary", "regular", "nonblocking",
    "recycled", "foreign", "inheritable", "read-pipe", "same-pipe", "spawn", "cancel"])
def test_uncertainty_never_retries_closes_borrowed_fds_or_uses_process_methods(setup, fault):
    s = setup
    s.fault = fault
    if fault == "foreign":
        s.attempt.verify_parent.side_effect = ValueError("PRIVATE foreign group")
    elif fault == "inheritable":
        s.inheritable.add(40)
    elif fault == "read-pipe":
        s.fcntl.return_value = os.O_RDONLY
    elif fault == "same-pipe":
        before = s.os.fstat.side_effect
        s.os.fstat.side_effect = lambda fd: before(42 if fd == 43 else fd)
    elif fault in {"spawn", "cancel"}:
        s.spawn.side_effect = KeyboardInterrupt() if fault == "cancel" else OSError("PRIVATE")
    with pytest.raises(KeyboardInterrupt if fault == "cancel" else ValueError,
                       match=None if fault == "cancel" else "^"+m.ERROR+"$"):
        s.owner.allocate("receipt", s.invocation("receipt"))
    with pytest.raises(ValueError):
        s.owner.allocate("receipt", s.invocation("receipt"))
    assert s.spawn.call_count == int(fault in {"post-boundary", "recycled", "spawn", "cancel"})
    assert all(fd == 90 for fd in s.closed)
    assert not s.spawn.return_value.mock_calls


@pytest.mark.parametrize("role", ["provider", "custody", "other", None, True])
def test_out_of_order_role_is_terminal_before_allocation(setup, role):
    s = setup
    with pytest.raises(ValueError):
        s.owner.allocate(role, s.invocation("receipt"))
    with pytest.raises(ValueError):
        s.owner.allocate("receipt", s.invocation("receipt"))
    assert not s.spawn.called


def test_fork_refuses_before_inherited_lock_or_boundary(setup):
    s = setup
    s.os.getpid = lambda: os.getpid()+1
    checks = s.checks
    with pytest.raises(ValueError):
        s.owner.allocate("receipt", s.invocation("receipt"))
    with pytest.raises(ValueError):
        s.owner.close()
    assert s.checks == checks and not s.spawn.called and not s.closed


def test_closed_allocator_cannot_launch_or_close_borrowed_boundary(setup):
    s = setup
    s.owner.close()
    with pytest.raises(ValueError):
        s.owner.allocate("receipt", s.invocation("receipt"))
    assert not s.spawn.called and not s.closed and not s.attempt._closed


def test_role_process_destructor_never_queues_numeric_reaping(monkeypatch):
    # It must be safe even if Popen construction failed before setting attrs.
    original = m._RoleProcess
    poll = Mock(side_effect=AssertionError("numeric PID polling forbidden"))
    monkeypatch.setattr(m.subprocess.Popen, "_internal_poll", poll)
    active = []
    monkeypatch.setattr(m.subprocess, "_active", active)
    child = original.__new__(original)
    child.__del__()
    child._child_created, child.returncode, child.pid = True, None, 999999
    child.__del__()
    assert not poll.called and active == []
