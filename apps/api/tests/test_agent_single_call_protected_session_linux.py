"""Joined seals/TLS/SCRAM/checkpoint SQL; GCS and local roles remain fixtures.

One separately bounded CI scenario also uses the actual boundary and owned broker
executable. No live issuer, GCS IAM, provider or native role launch is tested.
"""

import os
import sys

import pytest

if (sys.platform != "linux" or os.geteuid() != 0
        or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
        or os.environ.get("CIQ_AGENT_CONTROLLER_TEST") != "1"
        or os.environ.get("CIQ_HISTORY_CREDENTIAL_TEST") != "1"
        or not os.environ.get("CIQ_AGENT_RECOVERY_CONTAINER")):
    pytest.skip("disposable protected-entry integration only", allow_module_level=True)

import fcntl
import hashlib
import time
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from psycopg import sql
from sqlalchemy import text
from test_agent_history_connection_linux import tls as tls
from test_agent_history_witness_linux import append
from test_agent_history_witness_linux import witnessed as witnessed
from test_agent_single_call_authority_linux import authority as authority
from test_agent_single_call_history_store_linux import store as store

from ciq_api import agent_single_call_history_store as history
from ciq_api import agent_single_call_protected_session as m
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_broker_launch import OwnedBrokerAcquisition
from ciq_api.agent_history_connection import HistoryConnectionProfile
from ciq_api.agent_history_credentials import enrollment_digest
from ciq_api.agent_history_gcs_witness import GCSWitnessProfile
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from ciq_api.agent_single_call_session import OwnedSingleCallSession
from ciq_api.agent_single_call_supervisor import SupervisionResult

PACKAGE = Path(__file__).resolve().parents[3] / "deploy/agent-history/connection.sql"


@pytest.fixture
def joined(witnessed, tls, monkeypatch):
    s = witnessed
    roles = {**s.roles, "host": s.host_role}
    with s.admin.begin() as db:
        raw = db.connection.driver_connection
        raw.execute(sql.SQL(PACKAGE.read_text()).format(
            owner=sql.Identifier(s.owner), history=sql.Identifier("ciq_agent_history")))
        database_oid = raw.execute("SELECT oid FROM pg_database "
                                   "WHERE datname=current_database()").fetchone()[0]
        profiles = []
        for channel in ("writer", "recovery", "host"):
            role = roles[channel]
            raw.execute(sql.SQL("GRANT EXECUTE ON FUNCTION "
                "ciq_agent_history.connection(uuid,text,text) TO {}").format(sql.Identifier(role)))
            login_oid = raw.execute("SELECT oid FROM pg_roles WHERE rolname=%s",
                                    (role,)).fetchone()[0]
            profiles.append(HistoryConnectionProfile("history.ciq.example", "127.0.0.1", 5432,
                s.database, database_oid, role, login_oid, s.store_id, channel,
                hashlib.sha256(tls.ca).hexdigest()))
    for role in roles.values():
        tls.require_tls(role)
    append(s, 0)  # Explicit fixture enrollment before entry; no runtime bootstrap.
    witness = GCSWitnessProfile("ciq-dummy-witness", s.store_id,
        hashlib.sha256(s.pin.canonical().encode()).hexdigest(), hashlib.sha256(tls.ca).hexdigest())
    s.witness.close = Mock(return_value=False)
    monkeypatch.setattr(m, "GCSHistoryWitness", lambda *a, **kw: s.witness)
    real_broker = os.environ.get("CIQ_HISTORY_BROKER_JOIN") == "1"
    boundary = None
    if not real_broker:
        boundary = OwnedSingleCallBoundary()
        boundary.check = Mock(return_value=True)
        boundary.close = Mock(return_value=False)
        monkeypatch.setattr(m.OwnedSingleCallBoundary, "acquire", Mock(return_value=boundary))
    state = SimpleNamespace(profiles=tuple(profiles), witness=witness, fault=None,
                            descriptors=[], material=Mock(), local=Mock(), authority=None)
    def broker(attempt, pin_sha, enrollment_sha):
        assert attempt is state.boundary
        assert enrollment_sha == enrollment_digest(state.profiles, state.witness)
        now = int(time.time())
        doc = {"protocol": "single-call-history-credentials-v1", "pin_sha256": pin_sha,
            "enrollment_sha256": enrollment_sha, "issued_at": now, "expires_at": now+120,
            "passwords": {c: e.url.password for c, e in s.raw_engines.items()},
            "access_token": "DUMMY-protected-witness-oauth", "activation": "disabled",
            "dispatch_allowed": False}
        if state.fault == "credential-binding":
            doc["pin_sha256"] = "f"*64
        elif state.fault == "password":
            doc["passwords"]["host"] = "DUMMY-wrong-password-123456"
        raw = canonical_json(doc).encode()
        fd = os.memfd_create("ciq-joined-dummy", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        try:
            os.fchmod(fd, 0o600)
            assert os.write(fd, raw) == len(raw)
            fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW
                        | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
        except BaseException:
            os.close(fd)
            raise
        state.descriptors.append(fd)
        return fd
    def acquire(attempt, pin_sha, enrollment_sha):
        if not real_broker:
            return broker(attempt, pin_sha, enrollment_sha)
        state.boundary = attempt
        callback = OwnedBrokerAcquisition(lambda selected: broker(attempt,
            selected["pin_sha256"], selected["enrollment_sha256"]))
        fd = callback(attempt, pin_sha, enrollment_sha)
        assert attempt.broker_retired()  # Before consumer, connections or claim.
        state.broker_retired = True
        return fd
    def material(**channels):
        state.material()
        if state.fault == "material-cancel":
            raise KeyboardInterrupt()
        state.channels = channels
        # This fixture still mocks the local session. No receipt bridge/journal
        # is exercised here; actual native/bridge acceptance is a separate gate.
        return {"journal_directory_fd": 991,
                "ready_sha256": hashlib.sha256(s.records[0]).hexdigest()}
    def local_prepare(pin, authority, allocator, **kwargs):
        assert kwargs["attempt"] is state.boundary
        assert authority.admit(pin) == "fresh"
        state.authority = authority
        return state.local
    monkeypatch.setattr(OwnedSingleCallSession, "prepare", local_prepare)
    def run():
        try:
            for phase in (1, 2):
                history.append_single_call_history(state.channels["writer"], s.pin,
                    store_id=s.store_id, record=s.records[phase],
                    previous_sha256=hashlib.sha256(s.records[phase-1]).hexdigest())
            assert state.authority.admit(s.pin) == "fresh"
            return SupervisionResult("published", True)
        finally:
            state.local.close()
    state.local.run.side_effect = run
    state.local.close.return_value = True
    state.prepare = lambda: m.ProtectedSingleCallSession.prepare(s.pin,
        history_profiles=state.profiles, witness_profile=state.witness,
        history_ca_pem=tls.ca, witness_ca_pem=tls.ca, acquire_credentials=acquire,
        material_factory=material, platform=s.platform, allocator=Mock())
    state.s, state.boundary = s, boundary
    state.acquire, state.ca = acquire, tls.ca
    return state


@pytest.mark.skipif(not os.environ.get("CIQ_HISTORY_BRIDGE_JOIN"),
                    reason="requires its own original disposable systemd unit")
def test_receipt_barrier_commits_actual_journal_before_ack_under_original_unit(joined, monkeypatch):
    from contextlib import ExitStack

    from receipt_history_linux_fixture import fixture
    mode = os.environ["CIQ_HISTORY_BRIDGE_JOIN"]
    with ExitStack() as cleanup:
        fixture(joined, monkeypatch, mode, cleanup)
        owner = joined.prepare()
        result = owner.run()
        assert joined.broker_retired and joined.boundary._closed
        assert joined.local.close.call_count == 1
        assert result == (SupervisionResult("published", True) if mode == "success" else
                          SupervisionResult("quarantined", False) if mode == "outside" else
                          SupervisionResult("unavailable", True))
        assert joined.bridge_records == {"outside": 1, "issue-ack": 2}.get(mode, 3)
    print("PASS: original unit and owned broker join real receipt barrier and TLS/SCRAM history")
    print("SCOPE: synthetic issuer, conditional-store fixture, "
          "direct test role staging; no provider")


@pytest.mark.skipif(os.environ.get("CIQ_HISTORY_BROKER_JOIN") != "1",
                    reason="requires its own original disposable systemd unit")
def test_owned_broker_and_real_boundary_join_authenticated_history_before_material(joined):
    state, s = joined, joined.s
    owner = state.prepare()
    assert state.broker_retired and type(state.boundary) is OwnedSingleCallBoundary
    assert state.boundary.check() and state.material.call_count == 1
    assert owner.run() == SupervisionResult("published", True)
    assert state.boundary._closed and state.local.close.call_count == 1
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 1
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.record")) == 3
        assert db.scalar(text("SELECT fenced FROM ciq_agent_history.attempt")) is True
        assert db.scalar(text("SELECT sequence FROM ciq_agent_history.checkpoint")) == 7
    assert s.witness.current.head.sequence == 7 and s.witness.current.head.status == "ready"
    print("PASS: original unit and owned broker join sealed consumer, TLS/SCRAM and history")
    print("SCOPE: synthetic issuer, conditional-store fixture, manually driven local records")


def test_sealed_delivery_authenticated_claim_and_history_share_current_cursor(joined):
    state, s = joined, joined.s
    owner = state.prepare()
    assert owner.run() == SupervisionResult("published", True)
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 1
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.record")) == 3
        assert db.scalar(text("SELECT fenced FROM ciq_agent_history.attempt")) is True
        assert db.scalar(text("SELECT sequence FROM ciq_agent_history.checkpoint")) == 7
    assert s.witness.current.head.sequence == 7 and s.witness.current.head.status == "ready"
    state.boundary.close.assert_called_once()
    state.local.close.assert_called_once()
    for fd in state.descriptors:
        with pytest.raises(OSError):
            os.fstat(fd)


@pytest.mark.parametrize("fault", ["credential-binding", "password", "hostname", "login-oid",
                                   "outside-pending", "material-cancel"])
def test_joined_denial_before_local_access_and_original_fd_retirement(joined, fault):
    state, s = joined, joined.s
    state.fault = fault
    if fault in {"hostname", "login-oid"}:
        change = {"hostname": "wrong.ciq.example"} if fault == "hostname" else {"login_oid": 1}
        # Keep all three protected profiles coherent for hostname; OID only host.
        state.profiles = tuple(replace(p, **change) if fault == "hostname" or p.channel == "host"
                               else p for p in state.profiles)
    elif fault == "outside-pending":
        s.witness.current = replace(s.witness.current,
            head=replace(s.witness.current.head, status="pending", reservation="d"*64))
    with pytest.raises(KeyboardInterrupt if fault == "material-cancel" else ValueError):
        state.prepare()
    assert not state.local.run.called and not state.local.close.called
    assert state.material.call_count == int(fault == "material-cancel")
    state.boundary.close.assert_called_once()
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == int(
            fault == "material-cancel")
        if fault == "material-cancel":
            assert db.scalar(text("SELECT fenced FROM ciq_agent_history.attempt")) is True
    for fd in state.descriptors:
        with pytest.raises(OSError):
            os.fstat(fd)
