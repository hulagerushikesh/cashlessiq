"""Offline policy/fencing checks; actual manager retirement is disposable CI only."""

import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ciq_api import agent_single_call_boundary as m
from ciq_api import agent_single_call_cgroup as groups

NAME = m.PREFIX + 'a' * 32 + '.service'
PATH = '/system.slice/' + NAME


def original(monkeypatch):
    owned = m.OwnedSingleCallBoundary()
    owned._name, owned._path, owned._invocation = NAME, PATH, 'b' * 32
    answer = dict(m.POLICY, Id=NAME, ControlGroup=PATH, MainPID=str(os.getpid()),
                  InvocationID='b' * 32)
    probe = Mock(return_value=answer)
    monkeypatch.setattr(m, 'manager', probe)
    return owned, answer, probe


@pytest.mark.parametrize('key', sorted(m.POLICY))
def test_effective_manager_policy_cannot_drift(monkeypatch, key):
    owned, answer, _probe = original(monkeypatch)
    owned._manager()
    answer[key] = 'PRIVATE_CHANGED'
    with pytest.raises(ValueError, match='^' + m.ERROR + '$'):
        owned._manager()


@pytest.mark.parametrize('key,value', [
    ('Id', 'other.service'), ('MainPID', '1'), ('ControlGroup', '/system.slice'),
    ('InvocationID', 'c' * 32), ('InvocationID', '0' * 32), ('InvocationID', ''),
])
def test_no_matching_name_pid_or_new_invocation_adoption(monkeypatch, key, value):
    owned, answer, _probe = original(monkeypatch)
    answer[key] = value
    with pytest.raises(ValueError, match=m.ERROR):
        owned._manager()


@pytest.mark.parametrize('raw', [b'', b'0::/system.slice/x\n0::/other\n', b'1::/x\n',
                                  b'0::/x', b'0::/\xff\n'])
def test_malformed_membership_never_selects_a_group(monkeypatch, raw):
    monkeypatch.setattr(m, 'read_path', lambda _path: raw)
    with pytest.raises((ValueError, UnicodeError)):
        m.membership()


def ready(monkeypatch):
    owned, answer, probe = original(monkeypatch)
    owned._parent, owned._unit, owned._coordinator = 10, 20, 30
    owned._parent_identity, owned._unit_identity = (1, 10), (1, 20)
    owned._coordinator_identity = (1, 30)
    owned._ready = True
    monkeypatch.setattr(m, 'kernel_file', lambda fd, **kw: (1, fd))
    monkeypatch.setattr(m.os, 'stat', lambda path, **kw: SimpleNamespace(
        st_mode=0o40755, st_dev=1,
        st_ino=(10 if path == '/sys/fs/cgroup/system.slice' else
                30 if path == 'coordinator' else 20)))
    monkeypatch.setattr(m, 'membership', lambda: PATH + '/coordinator')
    owned._read = Mock(side_effect=lambda name: (
        b'' if name == 'cgroup.procs' else b'cpu memory pids\n'))
    return owned, answer, probe


@pytest.mark.parametrize('fault', ['manager', 'invocation', 'membership', 'unit', 'leaf',
                                   'controllers', 'root-populated', 'fork', 'cancel'])
def test_any_lost_boundary_is_terminal_without_repair(monkeypatch, fault):
    owned, answer, probe = ready(monkeypatch)
    assert owned.check()
    if fault == 'manager':
        probe.side_effect = OSError('PRIVATE')
    elif fault == 'invocation':
        answer['InvocationID'] = 'c' * 32
    elif fault == 'membership':
        monkeypatch.setattr(m, 'membership', lambda: '/system.slice/escaped')
    elif fault in ('unit', 'leaf'):
        number = 20 if fault == 'unit' else 30
        monkeypatch.setattr(m, 'kernel_file', lambda fd, **kw: (1, fd + (fd == number)))
    elif fault == 'controllers':
        owned._read = Mock(return_value=b'')
    elif fault == 'root-populated':
        owned._read = Mock(return_value=b'999\n')
    elif fault == 'fork':
        owned._pid = -1
    else:
        probe.side_effect = KeyboardInterrupt('PRIVATE')
    if fault == 'cancel':
        with pytest.raises(KeyboardInterrupt):
            owned.check()
    else:
        assert not owned.check()
    calls = probe.call_count
    assert not owned.check() and probe.call_count == calls
    with pytest.raises(ValueError, match=m.ERROR):
        owned.duplicate_parent()


def test_fenced_admission_preserves_original_parent_cleanup_but_closed_does_not(monkeypatch):
    owned, _answer, _probe = ready(monkeypatch)
    owned._fenced = True
    owned.verify_parent(20, (1, 20))
    closed = []
    monkeypatch.setattr(m.os, 'close', closed.append)
    assert owned.close() is False and closed == [30, 20, 10]
    assert owned.close() is False and not owned.check()
    with pytest.raises(ValueError, match=m.ERROR):
        owned.verify_parent(20, (1, 20))


def test_fork_refused_before_inherited_handles(monkeypatch):
    owned, _answer, probe = ready(monkeypatch)
    owned._pid = -1
    close = Mock()
    monkeypatch.setattr(m.os, 'close', close)
    with pytest.raises(ValueError, match=m.ERROR):
        owned.close()
    close.assert_not_called()
    probe.assert_not_called()


@pytest.mark.parametrize('answer', [b'', b'Type=exec\nType=exec\n', b'bad\n', b'x' * 16385])
def test_manager_response_shape_is_fixed(monkeypatch, answer):
    call = Mock(return_value=SimpleNamespace(returncode=0, stderr=b'', stdout=answer))
    monkeypatch.setattr(m.subprocess, 'run', call)
    with pytest.raises(ValueError, match=m.ERROR):
        m.manager(NAME)
    argv = call.call_args.args[0]
    assert argv[:2] == ('/usr/bin/systemctl', 'show') and argv[-1] == NAME
    assert call.call_args.kwargs['timeout'] == 2 and call.call_args.kwargs['env'] == {
        'LANG': 'C.UTF-8', 'LC_ALL': 'C'}


@pytest.mark.parametrize('platform', ['darwin', 'win32'])
def test_refuse_non_linux_before_proc_or_manager(monkeypatch, platform):
    monkeypatch.setattr(m.sys, 'platform', platform)
    probe = Mock(side_effect=AssertionError('no proc access'))
    monkeypatch.setattr(m, 'read_path', probe)
    with pytest.raises(ValueError, match=m.ERROR):
        m.OwnedSingleCallBoundary.acquire()
    probe.assert_not_called()


def test_untrusted_parent_is_not_a_path_selector():
    with pytest.raises(ValueError, match=groups.ERROR):
        groups.OwnedSingleCallCgroup('receipt', attempt='/system.slice/other.service')


@pytest.mark.parametrize('command_answer,code', [
    (None, 0), (b'', 0), (b'a(sasbttttuii) 0\n', 0),
    (b'a(sasbttttuii) 1 PRIVATE\n', 0), (b'unsupported', 1),
    (b'x' * 4097, 0), (b'as 0\n' * 6, 0),
])
def test_empty_commands_require_actual_typed_arrays_not_missing_show_text(
        monkeypatch, command_answer, code):
    real_manager = m.manager
    _owned, answer, _probe = original(monkeypatch)
    raw = ''.join(key + '=' + value + '\n' for key, value in answer.items()
                  if key not in m.COMMANDS).encode()
    empty = b'a(sasbttttuii) 0\n' * len(m.COMMANDS)
    call = Mock(side_effect=[
        SimpleNamespace(returncode=0, stderr=b'', stdout=raw),
        SimpleNamespace(returncode=code, stderr=b'',
                        stdout=empty if command_answer is None else command_answer),
    ])
    # original() replaces the public manager; exercise the real implementation.
    monkeypatch.setattr(m, 'manager', real_manager)
    monkeypatch.setattr(m.subprocess, 'run', call)
    if command_answer is None:
        assert m.manager(NAME) == answer
    else:
        with pytest.raises(ValueError, match=m.ERROR):
            m.manager(NAME)
    argv = call.call_args.args[0]
    assert argv[:5] == ('/usr/bin/busctl', '--system', '--no-pager', '--timeout=2s',
                        'get-property')
    assert argv[6] == ('/org/freedesktop/systemd1/unit/ciq_2dsingle_2dattempt_2d'
                       + 'a' * 32 + '_2eservice')
    assert argv[8:] == m.COMMANDS


@pytest.mark.parametrize('population', [b'', b'999\n', b'999\n1000\n'])
def test_broker_retirement_requires_only_original_coordinator(monkeypatch, population):
    owned, _, _ = ready(monkeypatch)
    owned._read = Mock(side_effect=lambda name, **kw: population if kw.get('fd') == 30
                       else b'' if name == 'cgroup.procs' else b'cpu memory pids\n')
    with pytest.raises(ValueError, match=m.ERROR):
        owned.broker_retired()
    owned._read.assert_called_with('cgroup.procs', fd=30)


def test_broker_retirement_uses_retained_original_leaf_after_fresh_boundary_check(monkeypatch):
    owned, _, probe = ready(monkeypatch)
    owned._read = Mock(side_effect=lambda name, **kw: f'{os.getpid()}\n'.encode()
        if kw.get('fd') == 30 else b'' if name == 'cgroup.procs' else b'cpu memory pids\n')
    assert owned.broker_retired()
    assert probe.called
    owned._read.assert_called_with('cgroup.procs', fd=30)
