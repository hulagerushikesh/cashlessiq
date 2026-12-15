"""Backend/binding/once-only contracts with no real credentials or processes."""

import hashlib
import json
import os
import sys
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from ciq_api import agent_history_issuer as m
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_broker import binding
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary


@pytest.fixture
def setup(monkeypatch):
    s = SimpleNamespace(wall=1000.5, mono=10, events=[], closed=[], raw=None)
    s.attempt = OwnedSingleCallBoundary()
    s.attempt.check = Mock(return_value=True)
    s.coordinates = ('ciq-single-attempt-'+'a'*32+'.service', 'b'*32, os.getpid())
    s.attempt.broker_binding = Mock(return_value=s.coordinates)
    s.selected = binding('c'*64, 'd'*64, *s.coordinates)
    s.os = SimpleNamespace(getpid=os.getpid, getresuid=lambda: (0, 0, 0),
        getresgid=lambda: (0, 0, 0), close=Mock(side_effect=s.closed.append))
    monkeypatch.setattr(m, 'os', s.os)
    monkeypatch.setattr(m, 'sys', SimpleNamespace(platform='linux', exception=sys.exception))
    monkeypatch.setattr(m, 'time', SimpleNamespace(time=lambda: s.wall, monotonic=lambda: s.mono))
    monkeypatch.setattr(m, 'token_hex', lambda size: 'e'*64)
    def issue(request):
        s.events.append('issue')
        s.request = request
        return m.HistoryCredentialGrant(request.sha256, 1000, 1120,
            tuple(SecretStr('DUMMY-password-'+c+'-0123456789') for c in m.CHANNELS),
            SecretStr('DUMMY-witness-oauth-token'))
    s.issue = Mock(side_effect=issue)
    s.admit = Mock(side_effect=lambda: (s.events.append('admit'), 'fresh')[1])
    def publish(raw):
        s.events.append('publish')
        s.raw = raw
        return 777
    s.publish = Mock(side_effect=publish)
    monkeypatch.setattr(m, '_publish', s.publish)
    s.owner = m.OwnedHistoryCredentialIssuer(s.attempt, pin_sha256='c'*64,
        enrollment_sha256='d'*64, issue=s.issue, admit=s.admit)
    return s


def test_inert_then_exact_challenge_and_bound_sealed_publication_once(setup):
    s = setup
    assert not s.issue.called and not s.publish.called
    assert s.owner(s.selected) == 777
    assert s.events == ['admit', 'issue', 'admit', 'publish']
    assert type(s.request) is m.HistoryCredentialRequest
    assert s.request.selected() == s.selected and s.request.nonce == 'e'*64
    assert s.request.sha256 == hashlib.sha256(
        canonical_json(s.request.document()).encode()).hexdigest()
    doc = json.loads(s.raw)
    assert doc['protocol'] == 'single-call-history-credentials-v2'
    assert doc['invocation_sha256'] == hashlib.sha256(
        canonical_json(s.selected).encode()).hexdigest()
    assert doc['nonce'] == 'e'*64 and doc['dispatch_allowed'] is False
    assert s.owner._issue is s.owner._admit is None and not s.closed
    with pytest.raises(ValueError):
        s.owner(s.selected)
    assert s.issue.call_count == s.publish.call_count == 1
    assert 'DUMMY' not in repr(s.owner) + repr(s.issue.return_value) + repr(s.request)
    assert s.owner.close() is False and not s.attempt._closed


@pytest.mark.parametrize('field,value', [('pin_sha256', 'f'*64),
    ('enrollment_sha256', 'f'*64), ('unit', 'ciq-single-attempt-'+'f'*32+'.service'),
    ('invocation', 'f'*32), ('coordinator_pid', 999999), ('dispatch_allowed', 0),
    ('extra', 'PRIVATE')])
def test_substituted_or_replayed_binding_never_contacts_backend(setup, field, value):
    s = setup
    with pytest.raises(ValueError, match='^'+m.ERROR+'$'):
        s.owner(s.selected | {field: value})
    with pytest.raises(ValueError):
        s.owner(s.selected)
    assert not s.issue.called and not s.publish.called and not s.closed


@pytest.mark.parametrize('fault', ['boundary', 'root', 'platform', 'admit', 'revoke',
    'backend', 'cancel', 'request', 'grant', 'bool-time', 'expired', 'longlife',
    'password', 'token', 'moved', 'publish', 'deadline', 'clock', 'late-boundary',
    'after-publication-expiry'])
def test_uncertain_issuance_is_terminal_and_original_published_fd_is_closed_once(setup, fault):
    s = setup
    original = s.issue.side_effect
    def issue(request):
        grant = original(request)
        if fault == 'request':
            return replace(grant, request_sha256='f'*64)
        if fault == 'grant':
            return {'passwords': 'PRIVATE'}
        if fault == 'bool-time':
            return replace(grant, issued_at=True)
        if fault == 'expired':
            return replace(grant, expires_at=1040)
        if fault == 'longlife':
            return replace(grant, expires_at=1301)
        if fault == 'password':
            return replace(grant, passwords=(SecretStr('short'),)*3)
        if fault == 'token':
            return replace(grant, access_token=SecretStr('PRIVATE\r\nheader'))
        if fault == 'moved':
            s.attempt.broker_binding.return_value = (s.coordinates[0], 'f'*32, s.coordinates[2])
        if fault == 'deadline':
            s.mono += 3
            s.wall += 3
        if fault == 'clock':
            s.wall -= 1
        if fault == 'late-boundary':
            s.attempt.check.side_effect = [False]
        if fault == 'after-publication-expiry':
            return replace(grant, expires_at=1047)
        return grant
    s.issue.side_effect = issue
    if fault == 'boundary':
        s.attempt.check.return_value = False
    elif fault == 'root':
        s.os.getresuid = lambda: (0, 1, 0)
    elif fault == 'platform':
        m.sys.platform = 'darwin'
    elif fault == 'admit':
        s.admit.return_value, s.admit.side_effect = 'recovery', None
    elif fault == 'revoke':
        s.admit.side_effect = ['fresh', 'denied']
    elif fault in {'backend', 'cancel'}:
        s.issue.side_effect = KeyboardInterrupt() if fault == 'cancel' else OSError('PRIVATE')
    elif fault == 'publish':
        s.publish.side_effect = OSError('PRIVATE')
    elif fault == 'after-publication-expiry':
        publish = s.publish.side_effect
        def expire(raw):
            s.wall, s.mono = 1002.5, 12
            return publish(raw)
        s.publish.side_effect = expire
    with pytest.raises(KeyboardInterrupt if fault == 'cancel' else ValueError,
                       match=None if fault == 'cancel' else '^'+m.ERROR+'$'):
        s.owner(s.selected)
    calls = s.issue.call_count
    with pytest.raises(ValueError):
        s.owner(s.selected)
    assert s.issue.call_count == calls
    assert s.closed == ([777] if fault in {'deadline', 'late-boundary',
                                         'after-publication-expiry'} else [])
    assert s.owner._issue is s.owner._admit is None


def test_cancellation_survives_failed_original_fd_close(setup):
    s = setup
    s.attempt.check.side_effect = [True, KeyboardInterrupt()]
    s.os.close.side_effect = OSError('PRIVATE close')
    with pytest.raises(KeyboardInterrupt):
        s.owner(s.selected)
    s.os.close.assert_called_once_with(777)


def test_fork_denies_before_inherited_lock_or_any_original_owner(setup):
    s = setup
    s.os.getpid = lambda: os.getpid()+1
    with pytest.raises(ValueError):
        s.owner(s.selected)
    with pytest.raises(ValueError):
        s.owner.close()
    assert not s.issue.called and not s.publish.called and not s.closed


def test_close_unused_never_issues_or_closes_borrowed_boundary(setup):
    s = setup
    assert s.owner.close() is False
    with pytest.raises(ValueError):
        s.owner(s.selected)
    assert not s.issue.called and not s.publish.called and not s.attempt._closed


@pytest.mark.parametrize('fault', ['low-fd', 'permissions', 'short-write', 'seal',
                                 'metadata', 'readback', 'cancel'])
def test_partial_capsule_publication_never_leaks_or_retries_original_fd(monkeypatch, fault):
    closed = []
    raw = b'DUMMY-private-capsule'
    descriptor = 0 if fault == 'low-fd' else 777
    system = SimpleNamespace(memfd_create=Mock(return_value=descriptor), MFD_CLOEXEC=1,
        MFD_ALLOW_SEALING=2, fchmod=Mock(), write=Mock(return_value=len(raw)),
        pread=Mock(return_value=raw), close=Mock(side_effect=closed.append))
    seals = SimpleNamespace(fcntl=Mock(), F_ADD_SEALS=1, F_SEAL_WRITE=2,
        F_SEAL_GROW=4, F_SEAL_SHRINK=8, F_SEAL_SEAL=16)
    metadata = Mock()
    monkeypatch.setattr(m, 'os', system)
    monkeypatch.setattr(m, 'fcntl', seals)
    monkeypatch.setattr(m, '_sealed', metadata)
    if fault == 'permissions':
        system.fchmod.side_effect = OSError()
    elif fault == 'short-write':
        system.write.return_value = len(raw)-1
    elif fault in {'seal', 'cancel'}:
        seals.fcntl.side_effect = KeyboardInterrupt() if fault == 'cancel' else OSError()
    elif fault == 'metadata':
        metadata.side_effect = ValueError()
    elif fault == 'readback':
        system.pread.return_value = b'DUMMY-altered'
    with pytest.raises(KeyboardInterrupt if fault == 'cancel' else (ValueError, OSError)):
        m._publish(raw)
    assert closed == [descriptor]
    if fault == 'low-fd':
        assert not system.write.called
