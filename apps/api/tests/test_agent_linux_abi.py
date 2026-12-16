"""Fixed typed ABI calls, unsupported host/error denial, never PID-based fallback."""

import ctypes
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ciq_api import agent_linux_abi as m


def test_fixed_syscall_shapes_no_discovery(monkeypatch):
    call = Mock(side_effect=[777, 888, 0])
    monkeypatch.setattr(m, "_call", call)
    assert m.os.memfd_create("ciq-dummy", m.os.MFD_CLOEXEC | m.os.MFD_ALLOW_SEALING) == 777
    assert m.os.pidfd_open(123, 0) == 888
    assert m.signal.pidfd_send_signal(888, 9) is None
    args = call.call_args_list
    assert [c.args[0] for c in args] == [319, 434, 424]
    assert args[0].args[1].value == b"ciq-dummy" and args[0].args[2].value == 3
    assert args[1].args[1].value == 123 and args[1].args[2].value == 0
    assert [a.value for a in args[2].args[1:]] == [888, 9, None, 0]
    assert m.os.P_PIDFD == 3


@pytest.mark.parametrize(
    "invoke",
    [
        lambda: m.memfd_create("bad\0name", 3),
        lambda: m.memfd_create("name", 4),
        lambda: m.pidfd_open(True),
        lambda: m.pidfd_open(1, 1),
        lambda: m.pidfd_send_signal(888, 15),
        lambda: m.pidfd_send_signal(888, 9, object()),
        lambda: m.pidfd_send_signal(True, 9),
    ],
)
def test_unapproved_parameters_never_reach_kernel(monkeypatch, invoke):
    call = Mock(side_effect=AssertionError("must not reach kernel"))
    monkeypatch.setattr(m, "_call", call)
    with pytest.raises(ValueError):
        invoke()
    assert not call.called


def test_unsupported_host_denied_before_library_load(monkeypatch):
    monkeypatch.setattr(m, "sys", SimpleNamespace(platform="darwin"))
    load = Mock()
    monkeypatch.setattr(m.ctypes, "CDLL", load)
    with pytest.raises(ValueError):
        m.pidfd_open(123)
    assert not load.called


@pytest.mark.parametrize("failure", [False, True])
def test_exact_libc_call_preserves_errno_and_has_no_retry(monkeypatch, failure):
    monkeypatch.setattr(m, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(m.platform, "machine", lambda: "x86_64")
    function = Mock(return_value=-1 if failure else 777)
    load = Mock(return_value=SimpleNamespace(syscall=function))
    monkeypatch.setattr(m.ctypes, "CDLL", load)
    monkeypatch.setattr(m.ctypes, "get_errno", lambda: 38)
    if failure:
        with pytest.raises(OSError) as error:
            m.pidfd_open(123)
        assert error.value.errno == 38
    else:
        assert m.pidfd_open(123) == 777
    assert load.call_args.args == ("/lib/x86_64-linux-gnu/libc.so.6",)
    assert load.call_args.kwargs == {"use_errno": True}
    assert function.restype is ctypes.c_long and function.call_count == 1
    assert function.call_args.args[0].value == 434
