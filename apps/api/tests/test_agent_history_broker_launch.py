"""Offline ownership/failure checks; actual isolated child acceptance is CI only."""

import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ciq_api import agent_history_broker_launch as m
from ciq_api import agent_history_broker_runner as runner
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary


@pytest.fixture
def setup(monkeypatch):
    s = SimpleNamespace(events=[], closed=[], fault=None)
    s.attempt = OwnedSingleCallBoundary()
    s.attempt.broker_binding = Mock(return_value=(
        "ciq-single-attempt-"+"c"*32+".service", "d"*32, os.getpid()))
    s.attempt.broker_retired = Mock(return_value=True)
    s.process = SimpleNamespace(pid=123, returncode=None)
    def wait(timeout):
        s.events.append("wait")
        if s.fault == "wait" and s.events.count("wait") == 1:
            raise TimeoutError("PRIVATE wait failure")
        if s.fault == "reap":
            raise TimeoutError("PRIVATE reap failure")
        s.process.returncode = 1 if s.fault == "exit" else 0
        return s.process.returncode
    s.process.wait = Mock(side_effect=wait)
    s.process.poll = Mock(side_effect=lambda: s.process.returncode)
    s.spawn = Mock(side_effect=lambda *a, **kw: (s.events.append("spawn"), s.process)[1])
    monkeypatch.setattr(m, "subprocess", SimpleNamespace(Popen=s.spawn, DEVNULL=-3))
    s.os = SimpleNamespace(getpid=os.getpid, listdir=lambda _: ["1"],
        get_inheritable=lambda _: False, pidfd_open=Mock(return_value=555),
        close=Mock(side_effect=s.closed.append))
    monkeypatch.setattr(m, "os", s.os)
    monkeypatch.setattr(m, "sys", SimpleNamespace(executable="/TRUSTED/python",
        flags=SimpleNamespace(isolated=True), dont_write_bytecode=True))
    monkeypatch.setattr(m.time, "monotonic", lambda: 100)
    s.signal = SimpleNamespace(SIGKILL=9, SIGCHLD=17, SIG_DFL=0,
        getsignal=lambda _: 0, pidfd_send_signal=Mock())
    monkeypatch.setattr(m, "signal", s.signal)
    s.poll = Mock()
    s.poll.poll.return_value = [(555, m.select.POLLIN | m.select.POLLHUP)]
    monkeypatch.setattr(m.select, "poll", lambda: s.poll)
    s.client = SimpleNamespace(fileno=lambda: 41, setsockopt=Mock(), close=Mock())
    s.server = SimpleNamespace(fileno=lambda: 42, setsockopt=Mock(), close=Mock())
    s.socket = SimpleNamespace(AF_UNIX=1, SOCK_SEQPACKET=5, SOL_SOCKET=1, SO_PASSCRED=16,
        socketpair=Mock(return_value=(s.client, s.server)))
    monkeypatch.setattr(m, "socket", s.socket)
    s.issue = Mock(return_value=777)
    s.sealed = Mock()
    monkeypatch.setattr(m, "_sealed", s.sealed)
    s.config = Mock(return_value=888)
    monkeypatch.setattr(m, "_public_binding", s.config)
    s.acquire = Mock(side_effect=lambda *a, **kw: (s.events.append("delivery"), 999)[1])
    monkeypatch.setattr(m.broker, "acquire", s.acquire)
    monkeypatch.setattr(m.broker, "_root", Mock())
    monkeypatch.setattr(m.broker, "read_path", lambda *a: f"PPid:\t{os.getpid()}\n".encode())
    s.owner = m.OwnedBrokerAcquisition(s.issue)
    s.call = lambda: s.owner(s.attempt, "a"*64, "b"*64)
    return s


def test_constructing_callback_does_nothing_and_success_reaps_before_transferring_fd(setup):
    s = setup
    assert not s.issue.called and not s.spawn.called
    assert s.call() == 999
    assert s.events == ["spawn", "delivery", "wait"]
    assert s.process.wait.call_count == 1 and not s.signal.pidfd_send_signal.called
    assert s.attempt.broker_retired.call_count == 2
    selected = s.issue.call_args.args[0]
    assert selected == s.config.call_args.args[0]
    assert selected["coordinator_pid"] == os.getpid()
    s.sealed.assert_called_once_with(777, 16384)
    assert s.closed == [888, 777, 555] and 999 not in s.closed
    assert s.server.close.called and not s.client.close.called  # acquire owns client.
    args, kw = s.spawn.call_args
    assert args == (("/TRUSTED/python", "-I", "-B", "-m",
        "ciq_api.agent_history_broker_runner", "--fds", "42", "888", "777"),)
    assert kw == dict(pass_fds=(42, 888, 777), close_fds=True, cwd="/",
        env={"LANG": "C.UTF-8"}, stdin=-3, stdout=-3, stderr=-3)
    with pytest.raises(ValueError, match=m.ERROR):
        s.call()
    assert s.issue.call_count == s.spawn.call_count == 1


@pytest.mark.parametrize("fault", ["source", "seal", "config", "socket", "spawn", "pidfd",
    "parent", "exchange", "exit", "wait", "reap", "quiet", "pidfd-poll", "close", "cancel"])
def test_uncertainty_consumes_call_releases_originals_and_withholds_response(setup, monkeypatch,
                                                                            fault):
    s = setup
    s.fault = fault
    if fault == "source":
        s.issue.side_effect = ValueError("PRIVATE source")
    elif fault == "seal":
        s.sealed.side_effect = ValueError()
    elif fault == "config":
        s.config.side_effect = OSError()
    elif fault == "socket":
        s.socket.socketpair.side_effect = OSError()
    elif fault == "spawn":
        s.spawn.side_effect = OSError()
    elif fault == "pidfd":
        s.os.pidfd_open.side_effect = OSError()
    elif fault == "parent":
        monkeypatch.setattr(m.broker, "read_path", lambda *a: b"PPid:\t666\n")
    elif fault in {"exchange", "cancel"}:
        s.acquire.side_effect = KeyboardInterrupt() if fault == "cancel" else ValueError()
    elif fault == "quiet":
        s.attempt.broker_retired.side_effect = [True, ValueError(), ValueError()]
    elif fault == "pidfd-poll":
        s.poll.poll.return_value = [(555, m.select.POLLNVAL)]
    elif fault == "close":
        def close(fd):
            s.closed.append(fd)
            if fd == 555:
                raise OSError()
        s.os.close.side_effect = close
    with pytest.raises(KeyboardInterrupt if fault == "cancel" else ValueError,
                       match=None if fault == "cancel" else "^"+m.ERROR+"$"):
        s.call()
    assert s.issue.call_count == 1
    if fault != "source":
        assert 777 in s.closed
    if s.config.called and fault not in {"source", "seal", "config"}:
        assert 888 in s.closed
    if s.os.pidfd_open.called and fault != "pidfd":
        assert 555 in s.closed
    if fault in {"exit", "wait", "reap", "quiet", "pidfd-poll", "close"}:
        assert 999 in s.closed
    assert len(s.closed) == len(set(s.closed))  # No recycled-number close retries.
    with pytest.raises(ValueError):
        s.call()
    assert s.issue.call_count == 1


def test_missing_pidfd_never_uses_numeric_pid_signaling(setup):
    s = setup
    s.os.pidfd_open.side_effect = OSError()
    s.fault = "reap"
    with pytest.raises(ValueError):
        s.call()
    assert not s.signal.pidfd_send_signal.called and s.process.wait.called
    assert 777 in s.closed and 888 in s.closed


def test_cancellation_is_preserved_across_all_cleanup_failures(setup):
    s = setup
    def cancel(*args, **kwargs):
        s.events.append("delivery")
        raise KeyboardInterrupt()
    s.acquire.side_effect = cancel
    s.process.wait.side_effect = OSError()
    def close(fd):
        if "delivery" in s.events:
            raise OSError()
        s.closed.append(fd)
    s.os.close.side_effect = close
    with pytest.raises(KeyboardInterrupt):
        s.call()
    assert s.os.close.call_args.args == (555,)


def test_cleanup_cancellation_wins_over_ordinary_error_but_all_descriptors_are_attempted(setup):
    s = setup
    s.acquire.side_effect = ValueError()
    s.process.wait.side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        s.call()
    assert 555 in s.closed and s.signal.pidfd_send_signal.called


def test_fork_denies_before_lock_and_close_consumes_unused_source(setup, monkeypatch):
    s = setup
    s.os.getpid = lambda: os.getpid()+1
    with pytest.raises(ValueError):
        s.call()
    with pytest.raises(ValueError):
        s.owner.close()
    assert not s.issue.called
    s.os.getpid = os.getpid
    s.owner.close()
    with pytest.raises(ValueError):
        s.call()
    assert not s.issue.called


@pytest.mark.parametrize("source", [True, None, -1, "777"])
def test_invalid_source_is_not_treated_as_owned_descriptor(setup, source):
    s = setup
    s.issue.return_value = source
    with pytest.raises(ValueError):
        s.call()
    assert not s.closed and not s.spawn.called


@pytest.mark.parametrize("fault", ["boundary", "occupied", "isolation", "threads", "sigchld"])
def test_prelaunch_denial_does_not_spawn(setup, fault):
    s = setup
    if fault == "boundary":
        s.attempt.broker_binding.side_effect = ValueError()
    elif fault == "occupied":
        s.attempt.broker_retired.return_value = False
    elif fault == "isolation":
        m.sys.flags.isolated = False
    elif fault == "threads":
        s.os.listdir = lambda _: ["1", "2"]
    else:
        s.signal.getsignal = lambda _: 1
    with pytest.raises(ValueError):
        s.call()
    assert not s.spawn.called
    assert s.issue.call_count == int(fault in {"threads", "sigchld"})


@pytest.mark.parametrize("inputs", [(3, 4, 5), (5, 3, 4), (40, 41, 42)])
def test_runner_remaps_only_selected_inherited_handles_without_collision(monkeypatch, inputs):
    table = dict(zip(inputs, ("socket", "binding", "capsule"), strict=True))
    closed, inheritable, next_fd = [], [], 60
    def duplicate(fd, *_):
        nonlocal next_fd
        next_fd += 1
        table[next_fd] = table[fd]
        return next_fd
    def close(fd):
        closed.append(fd)
        del table[fd]
    def dup2(fd, target, **kw):
        assert kw == {"inheritable": False}
        table[target] = table[fd]
    monkeypatch.setattr(runner, "os", SimpleNamespace(close=close, dup2=dup2,
        set_inheritable=lambda fd, value: inheritable.append((fd, value))))
    monkeypatch.setattr(runner, "fcntl", SimpleNamespace(fcntl=duplicate, F_DUPFD_CLOEXEC=1030))
    monkeypatch.setattr(runner, "sys", SimpleNamespace(argv=["runner", "--fds", *map(str, inputs)]))
    owned = set()
    runner._handoff(owned)
    assert table == {3: "socket", 4: "binding", 5: "capsule"} and owned == {3, 4, 5}
    assert set(closed) == {*inputs, 61, 62, 63}
    assert all(not value for _, value in inheritable)


@pytest.mark.parametrize("argv", [["r", "--fds", "3", "3", "5"],
    ["r", "--fds", "03", "4", "5"], ["r", "--fds", "-3", "4", "5"],
    ["r", "--fds", "2", "4", "5"], ["r", "--fds", "3", "4", "5", "6"],
    ["r", "--path", "3", "4", "5"], ["r", "--fds", "3", "4", "PRIVATE"]])
def test_invalid_handoff_never_claims_or_closes_arbitrary_descriptors(monkeypatch, argv):
    monkeypatch.setattr(runner, "sys", SimpleNamespace(argv=argv))
    owned = set()
    with pytest.raises(ValueError):
        runner._handoff(owned)
    assert not owned


@pytest.mark.parametrize("stage", ["copy", "map"])
def test_partial_handoff_retains_every_still_owned_handle_for_outer_cleanup(monkeypatch, stage):
    table = {3, 4, 5}
    def duplicate(fd, *_):
        if stage == "copy" and fd == 4:
            raise OSError()
        number = fd+60
        table.add(number)
        return number
    def close(fd):
        table.remove(fd)
    def dup2(fd, target, **kw):
        if stage == "map" and target == 4:
            raise OSError()
        table.add(target)
    monkeypatch.setattr(runner, "os", SimpleNamespace(close=close, dup2=dup2,
        set_inheritable=lambda *_: None))
    monkeypatch.setattr(runner, "fcntl", SimpleNamespace(fcntl=duplicate, F_DUPFD_CLOEXEC=1030))
    monkeypatch.setattr(runner, "sys", SimpleNamespace(argv=["r", "--fds", "3", "4", "5"]))
    owned = set()
    with pytest.raises(OSError):
        runner._handoff(owned)
    assert owned == table and owned
