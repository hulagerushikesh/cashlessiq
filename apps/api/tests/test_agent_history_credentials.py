"""Offline delivery/order/failure contracts; real Linux seals tested separately."""

import hashlib
import os
import stat
import sys
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest

from ciq_api import agent_history_credentials as m
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_connection import HistoryConnectionProfile
from ciq_api.agent_history_gcs_witness import GCSWitnessProfile
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary


def profiles():
    sql = tuple(HistoryConnectionProfile("history.ciq.example", "10.1.2.3", 5432,
        "ciq_history", 101, "ciq_"+channel, 201+i, UUID(int=1), channel, "a"*64)
        for i, channel in enumerate(m.CHANNELS))
    return sql, GCSWitnessProfile("ciq-witness", UUID(int=1), "b"*64, "c"*64)


def document():
    return {"protocol": "single-call-history-credentials-v1", "pin_sha256": "b"*64,
            "enrollment_sha256": m.enrollment_digest(*profiles()),
            "issued_at": 1000, "expires_at": 1100,
            "passwords": {c: "DUMMY-private-credential-"+c for c in m.CHANNELS},
            "access_token": "DUMMY-private-oauth-token",
            "activation": "disabled", "dispatch_allowed": False}


@pytest.fixture
def setup(monkeypatch):
    s = SimpleNamespace(doc=document(), wall=1001, mono=50, raw=None, closed=[])
    s.attempt = OwnedSingleCallBoundary()
    s.attempt.check = Mock(return_value=True)
    s.item = SimpleNamespace(st_dev=1, st_ino=2, st_mode=stat.S_IFREG | 0o600,
        st_uid=0, st_gid=0, st_nlink=0, st_size=0, st_mtime_ns=10, st_ctime_ns=11)
    def fstat(fd):
        assert fd == 777
        s.item.st_size = len(s.raw if s.raw is not None else canonical_json(s.doc).encode())
        return s.item
    s.os = SimpleNamespace(getpid=os.getpid, getresuid=lambda: (0, 0, 0),
        getresgid=lambda: (0, 0, 0), fstat=Mock(side_effect=fstat),
        get_inheritable=Mock(return_value=False),
        pread=Mock(side_effect=lambda *_: s.raw or canonical_json(s.doc).encode()),
        close=Mock(side_effect=s.closed.append))
    monkeypatch.setattr(m, "os", s.os)
    monkeypatch.setattr(m, "sys", SimpleNamespace(platform="linux", exception=sys.exception))
    monkeypatch.setattr(m, "time", SimpleNamespace(time=lambda: s.wall, monotonic=lambda: s.mono))
    monkeypatch.setattr(m, "fcntl", SimpleNamespace(F_SEAL_WRITE=1, F_SEAL_GROW=2,
        F_SEAL_SHRINK=4, F_SEAL_SEAL=8, F_GET_SEALS=9, fcntl=Mock(return_value=15)))
    return s


def receive(s, **kwargs):
    return m.SealedHistoryCredentials.receive(777, attempt=s.attempt, pin_sha256="b"*64,
        enrollment_sha256=m.enrollment_digest(*profiles()), **kwargs)


def bound_document(s):
    from ciq_api.agent_history_broker import binding
    coordinates = ('ciq-single-attempt-'+'a'*32+'.service', 'b'*32, os.getpid())
    s.attempt.broker_binding = Mock(return_value=coordinates)
    selected = binding(s.doc['pin_sha256'], s.doc['enrollment_sha256'], *coordinates)
    s.doc.update(protocol='single-call-history-credentials-v2', nonce='e'*64,
                 invocation_sha256=hashlib.sha256(canonical_json(selected).encode()).hexdigest())
    return coordinates


def test_v2_requires_independently_selected_current_original_invocation(setup):
    s = setup
    bound_document(s)
    owner = receive(s, invocation_bound=True)
    assert owner.access_token() == s.doc['access_token'] and s.closed == [777]
    assert s.attempt.broker_binding.call_count == 1


@pytest.mark.parametrize('fault', ['unit', 'invocation', 'pid', 'nonce',
                                 'downgrade', 'auto-detect'])
def test_v2_replay_downgrade_or_implicit_negotiation_is_denied_and_fd_closed(setup, fault):
    s = setup
    unit, invocation, pid = bound_document(s)
    if fault == 'unit':
        unit = 'ciq-single-attempt-'+'f'*32+'.service'
    elif fault == 'invocation':
        invocation = 'f'*32
    elif fault == 'pid':
        pid += 1
    elif fault == 'nonce':
        s.doc['nonce'] = 'invalid'
    elif fault == 'downgrade':
        s.doc = document()
    s.attempt.broker_binding.return_value = (unit, invocation, pid)
    with pytest.raises(ValueError, match='^'+m.ERROR+'$'):
        receive(s, invocation_bound=fault != 'auto-detect')
    assert s.closed == [777]


def test_copy_bound_capsule_without_path_lookup_and_release_original_fd(setup):
    s = setup
    owner = receive(s)
    assert s.closed == [777]
    s.os.pread.assert_called_once_with(777, m.MAX_BYTES+1, 0)
    for channel in m.CHANNELS:
        assert owner.password(channel) == s.doc["passwords"][channel]
    assert owner.access_token() == s.doc["access_token"]
    assert "private" not in repr(owner)
    owner.close()
    assert owner._passwords is owner._token is owner._attempt is None
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        owner.access_token()


@pytest.mark.parametrize("fault", ["boundary", "uid", "gid", "platform", "fd"])
def test_boundary_denial_only_closes_transferred_descriptor_without_reading(setup, fault):
    s, fd = setup, 777
    if fault == "boundary":
        s.attempt.check.return_value = False
    elif fault == "uid":
        s.os.getresuid = lambda: (0, 1, 0)
    elif fault == "gid":
        s.os.getresgid = lambda: (0, 1, 0)
    elif fault == "platform":
        m.sys.platform = "darwin"
    else:
        fd = True
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        m.SealedHistoryCredentials.receive(fd, attempt=s.attempt, pin_sha256="b"*64,
                                          enrollment_sha256="a"*64)
    assert s.closed == ([] if fault == "fd" else [777])
    assert not s.os.fstat.called and not s.os.pread.called


@pytest.mark.parametrize("key,value", [
    ("st_mode", stat.S_IFREG | 0o644), ("st_mode", stat.S_IFIFO | 0o600),
    ("st_uid", 1000), ("st_gid", 1000), ("st_nlink", 1),
])
def test_nonanonymous_or_exposed_capsule_denied_before_read(setup, key, value):
    s = setup
    setattr(s.item, key, value)
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        receive(s)
    assert s.closed == [777] and not s.os.pread.called


@pytest.mark.parametrize("fault", ["inheritable", "unsealed", "oversize", "duplicate", "extra",
    "noncanonical", "pin", "enrollment", "boolean-time", "old", "future", "expiring",
    "longlife", "missing-password", "short-password", "nul-password", "token", "dispatch"])
def test_invalid_capsules_never_return_material_and_close_once(setup, fault):
    s = setup
    if fault == "inheritable":
        s.os.get_inheritable.return_value = True
    elif fault == "unsealed":
        m.fcntl.fcntl.return_value = 7
    elif fault == "oversize":
        s.raw = b"x"*(m.MAX_BYTES+1)
    elif fault == "duplicate":
        s.raw = b'{"protocol":1,"protocol":2}'
    elif fault == "extra":
        s.doc["extra"] = True
    elif fault == "noncanonical":
        s.raw = canonical_json(s.doc).encode()+b"\n"
    elif fault == "pin":
        s.doc["pin_sha256"] = "a"*64
    elif fault == "enrollment":
        s.doc["enrollment_sha256"] = "a"*64
    elif fault == "boolean-time":
        s.doc["issued_at"] = True
    elif fault == "old":
        s.doc["issued_at"] = 990
    elif fault == "future":
        s.doc["issued_at"] = 1002
    elif fault == "expiring":
        s.doc["expires_at"] = 1040
    elif fault == "longlife":
        s.doc["expires_at"] = 1301
    elif fault == "missing-password":
        del s.doc["passwords"]["host"]
    elif fault == "short-password":
        s.doc["passwords"]["host"] = "short"
    elif fault == "nul-password":
        s.doc["passwords"]["host"] += "\x00"
    elif fault == "token":
        s.doc["access_token"] += "\r\nX:bad"
    else:
        s.doc["dispatch_allowed"] = 0
    with pytest.raises(ValueError, match="^"+m.ERROR+"$") as error:
        receive(s)
    assert s.closed == [777] and error.value.__suppress_context__


@pytest.mark.parametrize("fault", ["expired", "forward", "backward", "monotonic", "boundary"])
def test_expiry_or_clock_or_boundary_loss_permanently_clears_credentials(setup, fault):
    s = setup
    owner = receive(s)
    if fault == "expired":
        s.wall, s.mono = 1099, 148
    elif fault == "forward":
        s.wall += 2
    elif fault == "backward":
        s.wall -= 1
    elif fault == "monotonic":
        s.mono -= 1
    else:
        s.attempt.check.return_value = False
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        owner.access_token()
    assert owner._closed and owner._passwords is owner._token is None
    s.wall, s.mono, s.attempt.check.return_value = 1001, 50, True
    with pytest.raises(ValueError):
        owner.password("host")


def test_fork_refused_before_authority_or_credential_access(setup):
    s = setup
    owner = receive(s)
    s.attempt.check.reset_mock()
    s.os.getpid = lambda: os.getpid()+1
    with pytest.raises(ValueError):
        owner.access_token()
    with pytest.raises(ValueError):
        owner.close()
    s.attempt.check.assert_not_called()
    assert owner._token is not None  # Child may not release inherited owners.


@pytest.mark.parametrize("fault", [OSError("DUMMY private read"), KeyboardInterrupt()])
def test_read_cancellation_and_private_errors_close_descriptor_once(setup, fault):
    setup.os.pread.side_effect = fault
    with pytest.raises(KeyboardInterrupt if isinstance(fault, KeyboardInterrupt) else ValueError):
        receive(setup)
    assert setup.closed == [777]


def test_close_failure_does_not_return_live_credentials_or_hide_cancellation(setup):
    s = setup
    s.os.close.side_effect = OSError("DUMMY private close")
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        receive(s)
    s.os.pread.side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        receive(s)
    assert s.os.close.call_count == 2


@pytest.mark.parametrize("fault", ["order", "duplicate-name", "duplicate-oid", "scope", "store"])
def test_enrollment_binds_three_distinct_restricted_channels_and_one_store(fault):
    sql, witness = profiles()
    digest = m.enrollment_digest(sql, witness)
    assert len(digest) == 64 and digest == m.enrollment_digest(*profiles())
    if fault == "order":
        sql = sql[::-1]
    else:
        changes = {"duplicate-name": {"login_name": sql[0].login_name},
            "duplicate-oid": {"login_oid": sql[0].login_oid},
            "scope": {"database_oid": 102}, "store": {"store_id": UUID(int=2)}}[fault]
        sql = (*sql[:2], replace(sql[2], **changes))
    with pytest.raises(ValueError):
        m.enrollment_digest(sql, witness)
    assert hashlib.sha256(b"unrelated").hexdigest() != digest
