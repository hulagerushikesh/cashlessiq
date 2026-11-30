"""Offline admission/failure contracts; actual TLS/SCRAM acceptance is Linux CI."""

import hashlib
import os
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest

from ciq_api import agent_history_connection as m


def profile(**changes):
    return replace(m.HistoryConnectionProfile("history.ciq.example", "127.0.0.1", 5432,
        "ciq_history", 17001, "ciq_host", 17002, UUID(int=1), "host", "a"*64), **changes)


@pytest.mark.parametrize("changes", [
    {"hostname": "history.ciq.example,other.example"}, {"hostname": "/tmp"},
    {"hostname": "localhost"}, {"hostname": "-bad.example"}, {"hostname": "A.example"},
    {"hostname": "a." + "b"*64 + ".example"}, {"address_ipv4": "127.0.0.1,1.1.1.1"},
    {"address_ipv4": "::1"}, {"address_ipv4": "0.0.0.0"},
    {"address_ipv4": "224.0.0.1"}, {"address_ipv4": "255.255.255.255"},
    {"port": True}, {"port": 0}, {"port": 65536}, {"database_name": "db options=bad"},
    {"database_name": "postgresql://bad"}, {"login_name": "x"*64},
    {"database_oid": True}, {"login_oid": 0}, {"database_oid": 2**32},
    {"store_id": "not-uuid"}, {"store_id": UUID(int=0)}, {"channel": "owner"},
    {"ca_sha256": "A"*64},
])
def test_reject_ambiguous_or_unpinned_profiles(changes):
    with pytest.raises(ValueError):
        profile(**changes).validate()


def test_profile_has_no_endpoint_repr_and_accepts_one_private_address():
    value = profile(address_ipv4="10.2.3.4")
    value.validate()
    assert "10.2.3.4" not in repr(value) and "ciq_host" not in repr(value)


@pytest.fixture
def prepared(monkeypatch):
    # Avoid pretending a mocked seal or Mac test is actual Linux protection.
    # This object starts AFTER prepare; Linux tests exercise the real memfd.
    p = profile()
    owner = m.AuthenticatedHistoryEngine()
    owner._profile, owner._password, owner._ca = p, "DUMMY-password-123456", 987
    owner._closed = False
    events = []

    class Connection:
        pgconn = SimpleNamespace(ssl_in_use=True)
        def execute(self, statement, params):
            events.append("identity")
            assert statement == "SELECT ciq_agent_history.connection(%s,%s,%s)"
            assert params[:2] == (p.store_id, p.channel)
            answer = {"protocol": "single-call-history-connection-v1", "store_id": str(p.store_id),
                "channel": p.channel, "nonce": params[2], "database_oid": p.database_oid,
                "database_name": p.database_name, "login_oid": p.login_oid,
                "login_name": p.login_name, "activation": "disabled", "dispatch_allowed": False}
            answer.update(changes)
            return SimpleNamespace(fetchone=lambda: (answer,))
        @contextmanager
        def transaction(self):
            events.append("begin")
            yield
            events.append("commit")
            if commit_fault[0] is not None:
                raise commit_fault[0]
        def close(self):
            events.append("close")

    changes, commit_fault = {}, [None]
    connection = Connection()
    connect = Mock(return_value=connection)
    import psycopg
    monkeypatch.setattr(psycopg, "connect", connect)
    for key in list(os.environ):
        if key.startswith("PG"):
            monkeypatch.delenv(key)
    return SimpleNamespace(owner=owner, connection=connection, connect=connect, events=events,
                           changes=changes, commit_fault=commit_fault)


def test_fixed_options_fresh_nonce_and_commit_before_connection_return(prepared):
    s = prepared
    nonces = []
    original = s.connection.execute
    def capture(statement, params):
        nonces.append(params[2])
        return original(statement, params)
    s.connection.execute = capture
    for _ in range(2):
        assert s.owner._connect() is s.connection and s.events[-1] == "commit"
    assert len(set(nonces)) == 2 and all(len(value) == 64 for value in nonces)
    options = s.connect.call_args.kwargs
    assert options["hostaddr"] == "127.0.0.1" and options["host"] == "history.ciq.example"
    assert options["sslmode"] == "verify-full" and options["sslcertmode"] == "disable"
    assert options["require_auth"] == "scram-sha-256" and options["channel_binding"] == "require"
    assert options["sslrootcert"] == "/proc/self/fd/987" and options["connect_timeout"] == 2
    assert options["target_session_attrs"] == "read-write" and options["prepare_threshold"] is None
    assert "statement_timeout=1000" in options["options"]


@pytest.mark.parametrize("changes", [
    {"nonce": "b"*64}, {"store_id": str(UUID(int=2))}, {"channel": "writer"},
    {"database_oid": 17002}, {"database_name": "other"}, {"login_oid": 17001},
    {"login_name": "other"}, {"dispatch_allowed": 0}, {"activation": "enabled"},
    {"extra": "private"},
])
def test_wrong_identity_closes_and_fences_before_any_application_statement(prepared, changes):
    s = prepared
    s.changes.update(changes)
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        s.owner._connect()
    assert s.events == ["begin", "identity", "close"] and s.owner._closed
    with pytest.raises(ValueError):
        s.owner._connect()
    assert s.connect.call_count == 1


@pytest.mark.parametrize("fault", [OSError("DUMMY private text"), KeyboardInterrupt()])
def test_uncertain_identity_commit_never_returns_or_reconnects(prepared, fault):
    s = prepared
    s.commit_fault[0] = fault
    with pytest.raises(type(fault) if isinstance(fault, KeyboardInterrupt) else ValueError):
        s.owner._connect()
    assert s.events == ["begin", "identity", "commit", "close"] and s.owner._closed
    with pytest.raises(ValueError):
        s.owner._connect()
    assert s.connect.call_count == 1


def test_cleartext_connection_rejected_without_identity_query(prepared):
    s = prepared
    s.connection.pgconn.ssl_in_use = False
    with pytest.raises(ValueError):
        s.owner._connect()
    assert s.events == ["close"]


def test_foreign_pid_refused_before_pool_or_credentials(prepared, monkeypatch):
    s = prepared
    monkeypatch.setattr(m.os, "getpid", lambda: s.owner._pid + 1)
    with pytest.raises(ValueError), s.owner.begin():
        pytest.fail("inherited engine entered")
    assert not s.connect.called


def test_pg_service_environment_refused_before_connect(prepared, monkeypatch):
    monkeypatch.setenv("PGSERVICE", "DUMMY-private")
    with pytest.raises(ValueError):
        prepared.owner._connect()
    assert not prepared.connect.called


def test_application_failure_fences_and_hides_private_error(prepared):
    @contextmanager
    def begin():
        yield "DUMMY"
    prepared.owner._engine = SimpleNamespace(begin=begin)
    with pytest.raises(ValueError, match="^"+m.ERROR+"$") as error, prepared.owner.begin():
        raise OSError("DUMMY private query and password")
    assert error.value.__suppress_context__ and prepared.owner._closed


@pytest.mark.parametrize("kwargs", [
    {"ca_pem": b"wrong", "password": "DUMMY-password-123456"},
    {"ca_pem": b"public", "password": "short"},
])
def test_invalid_credentials_fail_before_memfd_or_network(monkeypatch, kwargs):
    monkeypatch.setattr(m.sys, "platform", "linux")
    p = profile(ca_sha256=hashlib.sha256(b"public").hexdigest())
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        m.AuthenticatedHistoryEngine.prepare(p, **kwargs)


@pytest.mark.parametrize("fault", [None, OSError("DUMMY private"), KeyboardInterrupt()])
def test_close_clears_credentials_and_attempts_ca_close_after_dispose_failure(prepared,
                                                                            monkeypatch, fault):
    s = prepared
    closed = Mock()
    monkeypatch.setattr(m.os, "close", closed)
    s.owner._engine = Mock(dispose=Mock(side_effect=fault))
    if fault is None:
        s.owner.close()
    else:
        expected_error = KeyboardInterrupt if isinstance(fault, KeyboardInterrupt) else ValueError
        with pytest.raises(expected_error):
            s.owner.close()
    closed.assert_called_once_with(987)
    assert s.owner._closed and s.owner._password is None and s.owner._ca is None
    assert s.owner._engine is None
