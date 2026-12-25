"""Actual checkpoint/claim composition with dummy TLS, broker and local runtime.

No test here authenticates a cloud account, issues credentials or starts roles.
"""

import hashlib
import os
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from history_witness_fixture import ConditionalWitness
from single_call_fixtures import call_material
from test_agent_history_credentials import profiles

from ciq_api import agent_single_call_protected_session as m
from ciq_api.agent_history_witness import WitnessedHistoryEngine, WitnessHead
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from ciq_api.agent_single_call_independent_session import IndependentSingleCallSession
from ciq_api.agent_single_call_supervisor import SupervisionResult


@pytest.fixture
def setup(monkeypatch):
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1"})
    sql, witness_profile = profiles()
    pin_sha = hashlib.sha256(pin.canonical().encode()).hexdigest()
    witness_profile = replace(witness_profile, pin_sha256=pin_sha)
    s = SimpleNamespace(pin=pin, sql=sql, profile=witness_profile, events=[], fault=None,
                        cleanup_fault=None, engines=[], wrappers=[], material_fault=None)
    s.attempt = OwnedSingleCallBoundary()
    s.attempt.check = Mock(return_value=True)
    def event(name, value=None):
        s.events.append(name)
        if s.fault == name:
            raise OSError("DUMMY private acquisition failure")
        return value
    def close(name):
        def release():
            s.events.append("close-"+name)
            if s.cleanup_fault == name:
                raise OSError("DUMMY private close failure")
            if s.cleanup_fault == "cancel-"+name:
                raise KeyboardInterrupt()
            return True
        return release
    s.attempt.close = Mock(side_effect=close("boundary"))
    monkeypatch.setattr(m.OwnedSingleCallBoundary, "acquire",
                        Mock(side_effect=lambda: event("boundary", s.attempt)))
    s.credentials = Mock()
    s.credentials.password.side_effect = lambda c: event("password-"+c, "DUMMY-password-"+c)
    s.credentials.close.side_effect = close("credentials")
    s.acquire = Mock(side_effect=lambda *args: event("broker", 777))
    s.receive = Mock(side_effect=lambda *args, **kw: event("receive", s.credentials))
    monkeypatch.setattr(m.SealedHistoryCredentials, "receive", s.receive)
    s.witness = ConditionalWitness(WitnessHead(witness_profile.store_id, pin_sha,
                                              0, "a"*64, "b"*64))
    s.witness.events = s.events
    s.witness.close = Mock(side_effect=close("witness"))
    s.gcs = Mock(side_effect=lambda *args, **kw: event("witness", s.witness))
    monkeypatch.setattr(m, "GCSHistoryWitness", s.gcs)
    sql_state = {"sha": "b"*64}  # Independent of the outside record, as in PostgreSQL.
    def make_engine(profile, **kwargs):
        channel = profile.channel
        event("engine-"+channel)
        engine = SimpleNamespace(close=Mock(side_effect=close("sql-"+channel)))
        def scalar(statement, params):
            name = str(statement).split(".")[-1].split("(")[0]
            event(name)
            if name == "host":
                action = params["action"]
                event(action)
                return {"protocol": "single-call-host-authority-v1",
                    "store_id": str(witness_profile.store_id), "pin_sha256": pin_sha,
                    "capability_sha256": hashlib.sha256(params["capability"].encode()).hexdigest(),
                    "nonce": params["nonce"], "action": action,
                    "status": "retired" if action == "retire" else "fresh",
                    "activation": "disabled", "dispatch_allowed": False}
            after = name == "checkpoint_close"
            if after:
                sql_state["sha"] = "c"*64
            return {"protocol": "single-call-history-checkpoint-v1",
                "store_id": str(witness_profile.store_id), "pin_sha256": pin_sha,
                "sequence": params["sequence"]+int(after),
                "epoch": params["next"] if after else params["epoch"],
                "state_sha256": sql_state["sha"],
                "activation": "disabled", "dispatch_allowed": False}
        @contextmanager
        def begin():
            event("sql-begin-"+channel)
            yield SimpleNamespace(scalar=scalar)
            event("sql-commit-"+channel)
        engine.begin = begin
        s.engines.append(engine)
        return engine
    s.engine_factory = Mock(side_effect=make_engine)
    monkeypatch.setattr(m.AuthenticatedHistoryEngine, "prepare", s.engine_factory)
    def wrapper(*args, **kwargs):
        event("wrapper-"+kwargs["channel"])
        value = WitnessedHistoryEngine(*args, **kwargs)
        original = value.close
        def release():
            close("wrapper-"+kwargs["channel"])()
            return original()
        value.close = Mock(side_effect=release)
        s.wrappers.append(value)
        return value
    monkeypatch.setattr(m, "WitnessedHistoryEngine", wrapper)
    s.platform = Mock(admit=Mock(return_value="fresh"))
    s.local = Mock(close=Mock(side_effect=close("local")))
    s.local.run.side_effect = lambda: (event("local-run"), s.local.close(),
                                     SupervisionResult("published", True))[-1]
    s.local_prepare = Mock(side_effect=lambda *a, **kw: event("local-prepare", s.local))
    from ciq_api.agent_single_call_session import OwnedSingleCallSession
    monkeypatch.setattr(OwnedSingleCallSession, "prepare", s.local_prepare)
    def material(**kwargs):
        event("material")
        assert set(kwargs) == {"writer", "recovery"}
        assert all(type(value) is WitnessedHistoryEngine for value in kwargs.values())
        if s.material_fault is not None:
            raise s.material_fault
        return {"journal_directory_fd": 991, "ready_sha256": "d"*64}
    s.material = Mock(side_effect=material)
    s.prepare = lambda: m.ProtectedSingleCallSession.prepare(pin,
        history_profiles=s.sql, witness_profile=s.profile, history_ca_pem=b"DUMMY SQL CA",
        witness_ca_pem=b"DUMMY HTTPS CA", acquire_credentials=s.acquire,
        material_factory=s.material, platform=s.platform, allocator=Mock())
    return s


def closed(s):
    return [event for event in s.events if event.startswith("close-")]


@pytest.mark.parametrize("fault", [None, "local", "outside-denial", "lost-confirmation"])
def test_local_proof_is_bracketed_by_original_witness_and_locked_sql(setup, fault):
    from ciq_api.agent_history_witness import deny_history_witness

    s = setup
    session = s.prepare()
    authority = session._session._authority
    s.events.clear()

    def proof():
        assert s.witness.current.head.status == "pending"
        s.events.append("local-proof")
        if fault == "local":
            raise ValueError("PRIVATE local proof failure")
        if fault == "outside-denial":
            deny_history_witness(s.witness, pause=Mock())
        if fault == "lost-confirmation":
            s.witness.fault = "confirm"

    outcome = authority.admit_bracketed(s.pin, proof)
    assert outcome == ("fresh" if fault is None else "denied")
    assert s.events[:6] == ["read", "sql-begin-host", "checkpoint_open",
                             "host", "check", "local-proof"]
    assert s.events.count("check") == 1
    assert s.events.index("local-proof") < s.events.index("checkpoint_close")
    assert s.events.index("checkpoint_close") < s.events.index("sql-commit-host")
    assert s.events[-1] == "read"  # Confirmed after COMMIT, without another write.
    if fault is not None:
        before = list(s.events)
        assert authority.admit_bracketed(s.pin, proof) == "denied"
        assert s.events == before
    session.close()


def default_allocator_prepare(s):
    return m.ProtectedSingleCallSession.prepare(s.pin,
        history_profiles=s.sql, witness_profile=s.profile, history_ca_pem=b"DUMMY SQL CA",
        witness_ca_pem=b"DUMMY HTTPS CA", acquire_credentials=s.acquire,
        material_factory=s.material, platform=s.platform)


def test_default_allocator_borrows_original_boundary_and_closes_after_session(setup, monkeypatch):
    s = setup
    allocator = Mock()
    allocator.close.side_effect = lambda: s.events.append("close-allocator")
    def prepare(attempt):
        assert attempt is s.attempt and s.events == ["boundary"]
        s.events.append("allocator")
        return allocator
    monkeypatch.setattr(m.SupervisedNativeAllocator, "prepare", prepare)
    owner = default_allocator_prepare(s)
    assert s.local_prepare.call_args.args[2] is allocator
    assert s.events.index("allocator") < s.events.index("broker")
    assert owner.run() == SupervisionResult("published", True)
    assert closed(s)[-2:] == ["close-allocator", "close-boundary"]
    assert s.events.index("retire") < s.events.index("close-allocator")


@pytest.mark.parametrize("failure", ["allocator", "broker", "close-allocator"])
def test_default_allocator_failure_does_not_lose_boundary_or_borrowed_owners(
    setup, monkeypatch, failure,
):
    s = setup
    allocator = Mock()
    def release():
        s.events.append("close-allocator")
        if failure == "close-allocator":
            raise OSError("PRIVATE cleanup")
    allocator.close.side_effect = release
    def prepare(attempt):
        assert attempt is s.attempt
        if failure == "allocator":
            raise OSError("PRIVATE allocation")
        return allocator
    monkeypatch.setattr(m.SupervisedNativeAllocator, "prepare", prepare)
    if failure == "broker":
        s.acquire.side_effect = OSError("PRIVATE credential acquisition")
    if failure == "close-allocator":
        assert default_allocator_prepare(s).run() == SupervisionResult("quarantined", False)
    else:
        with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
            default_allocator_prepare(s)
    assert closed(s)[-1] == "close-boundary"
    assert allocator.close.call_count == int(failure != "allocator")
    if failure == "allocator":
        assert not s.acquire.called


def test_boundary_first_both_stores_before_private_material_and_boundary_last(setup):
    s = setup
    owner = s.prepare()
    assert type(owner._session) is IndependentSingleCallSession
    assert s.events[:4] == ["boundary", "broker", "receive", "witness"]
    assert s.events.index("pending") < s.events.index("sql-begin-host")
    assert s.events.index("claim") < s.events.index("sql-commit-host")
    committed = s.events.index("sql-commit-host")
    assert s.events[committed+1] == "read"  # Exact held version, still this owner's.
    assert committed+1 < s.events.index("material") and "ready" not in s.events
    assert s.events.index("material") < s.events.index("local-prepare")
    s.acquire.assert_called_once_with(s.attempt, s.profile.pin_sha256,
                                    m.enrollment_digest(s.sql, s.profile))
    assert s.gcs.call_args.kwargs["access_token"] == s.credentials.access_token
    for wrapper, engine, channel in zip(s.wrappers, s.engines,
                                        ("writer", "recovery", "host"), strict=True):
        assert wrapper._engine is engine and wrapper._witness is s.witness
        assert wrapper._channel == channel
        assert wrapper._cursor is s.wrappers[0]._cursor
    assert s.local_prepare.call_args.kwargs["attempt"] is s.attempt
    barrier = s.local_prepare.call_args.kwargs["receipt_history"]
    assert barrier == {"writer": s.wrappers[0], "store_id": s.profile.store_id,
                       "journal_directory_fd": 991, "ready_sha256": "d"*64}
    assert owner.run() == SupervisionResult("published", True)
    assert closed(s) == ["close-local", "close-wrapper-host", "close-sql-host",
        "close-wrapper-recovery", "close-sql-recovery", "close-wrapper-writer",
        "close-sql-writer", "close-witness", "close-credentials", "close-boundary"]
    assert s.events.index("close-local") < s.events.index("retire")
    assert s.events.count("claim") == s.events.count("retire") == 1
    # The claim reserves and confirms; retirement re-reads and settles, once.
    assert [event for event in s.events if event in {"read", "pending", "ready"}] == [
        "read", "pending", "read", "read", "ready"]
    assert s.witness.current.head.sequence == 2 and s.witness.current.head.status == "ready"
    assert not owner.close()
    with pytest.raises(ValueError, match=m.ERROR):
        owner.run()


@pytest.mark.parametrize("stage", ["boundary", "broker", "receive", "witness",
    "engine-writer", "wrapper-writer", "engine-recovery", "wrapper-recovery",
    "engine-host", "wrapper-host", "claim", "sql-commit-host", "material", "local-prepare"])
def test_partial_acquisition_closes_only_retained_originals_in_reverse_order(setup, stage):
    s = setup
    s.fault = stage
    with pytest.raises(ValueError, match="^"+m.ERROR+"$") as error:
        s.prepare()
    assert error.value.__suppress_context__
    if stage == "boundary":
        assert s.events == ["boundary"] and not s.acquire.called
    else:
        assert closed(s)[-1] == "close-boundary"
    assert all(engine.close.call_count == 1 for engine in s.engines)
    assert all(wrapper.close.call_count == 1 for wrapper in s.wrappers)
    assert s.events.count("claim") <= 1
    assert s.events.count("retire") == (1 if stage in {"material", "local-prepare"} else 0)
    assert not s.local.run.called
    if stage in {"claim", "sql-commit-host"}:
        assert s.witness.current.head.status == "pending" and not s.material.called


@pytest.mark.parametrize("stage", ["read", "before-pending", "after-pending", "confirm"])
def test_outside_uncertainty_stops_before_private_material_and_never_retries(setup, stage):
    s = setup
    s.witness.fault = stage
    with pytest.raises(ValueError, match=m.ERROR):
        s.prepare()
    assert not s.material.called and not s.local_prepare.called
    assert s.events.count("claim") <= 1 and "retire" not in s.events
    assert closed(s)[-3:] == ["close-witness", "close-credentials", "close-boundary"]


@pytest.mark.parametrize("fault", [OSError("DUMMY private material"), KeyboardInterrupt()])
def test_lazy_material_failure_retires_original_claim_before_connection_cleanup(setup, fault):
    s = setup
    s.material_fault = fault
    with pytest.raises(KeyboardInterrupt if isinstance(fault, KeyboardInterrupt) else ValueError):
        s.prepare()
    assert s.events.count("claim") == s.events.count("retire") == 1
    assert s.events.index("retire") < s.events.index("close-sql-host")
    assert not s.local_prepare.called and closed(s)[-1] == "close-boundary"


@pytest.mark.parametrize("name", ["local", "wrapper-host", "sql-host", "sql-recovery",
    "sql-writer", "witness", "credentials", "boundary"])
def test_cleanup_uncertainty_quarantines_and_still_attempts_every_owner(setup, name):
    s = setup
    owner = s.prepare()
    s.cleanup_fault = name
    assert owner.run() == SupervisionResult("quarantined", False)
    assert closed(s)[-1] == "close-boundary"
    assert len(closed(s)) == 10 and not owner.close()


def test_cleanup_cancellation_survives_and_outermost_boundary_still_released(setup):
    s = setup
    owner = s.prepare()
    s.cleanup_fault = "cancel-sql-host"
    with pytest.raises(KeyboardInterrupt):
        owner.run()
    assert len(closed(s)) == 10 and closed(s)[-1] == "close-boundary"


def test_unrun_close_retires_local_then_claim_then_credentials_and_boundary(setup):
    s = setup
    owner = s.prepare()
    assert owner.close() and not owner.close() and not s.local.run.called
    assert s.events.index("close-local") < s.events.index("retire")
    assert closed(s)[-1] == "close-boundary"


def test_fork_refuses_before_inherited_lock_or_original_owners(setup, monkeypatch):
    s = setup
    owner = s.prepare()
    before = list(s.events)
    monkeypatch.setattr(m, "os", SimpleNamespace(getpid=lambda: os.getpid()+1))
    with pytest.raises(ValueError):
        owner.run()
    with pytest.raises(ValueError):
        owner.close()
    assert s.events == before
    monkeypatch.setattr(m, "os", os)
    assert owner.close()


def test_profile_or_pin_substitution_never_requests_credentials(setup):
    s = setup
    s.profile = replace(s.profile, pin_sha256="f"*64)
    with pytest.raises(ValueError):
        s.prepare()
    assert not s.acquire.called and closed(s) == ["close-boundary"]


def test_invalid_factory_result_cannot_override_original_boundary(setup):
    s = setup
    s.material.side_effect = lambda **kw: {"attempt": OwnedSingleCallBoundary()}
    with pytest.raises(ValueError):
        s.prepare()
    assert not s.local_prepare.called
    assert s.events.count("claim") == s.events.count("retire") == 1


@pytest.mark.parametrize("material", [{}, {"receipt_history": {}},
    {"journal_directory_fd": 991}, {"ready_sha256": "d"*64}])
def test_protected_entry_has_no_local_only_receipt_fallback(setup, material):
    s = setup
    s.material.side_effect = lambda **kw: material
    with pytest.raises(ValueError):
        s.prepare()
    assert not s.local_prepare.called
    assert s.events.count("claim") == s.events.count("retire") == 1
