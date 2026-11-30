"""Real prepared owner chain with synthetic SQL/platform/native allocations."""

import hashlib
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_agent_single_call_host import setup as host_setup  # noqa: F401
from test_agent_single_call_inputs import setup as input_setup  # noqa: F401
from test_agent_single_call_runtime import VALUES
from test_agent_single_call_runtime import setup as runtime_setup  # noqa: F401
from test_agent_single_call_session import released
from test_agent_single_call_session import setup as local_setup  # noqa: F401

from ciq_api import agent_single_call_independent_session as m
from ciq_api.agent_single_call_supervisor import ROLES, SupervisionResult


@pytest.fixture
def setup(request):
    s = request.getfixturevalue("local_setup")
    s.engine, s.db, s.store = Mock(), Mock(), uuid4()
    s.events, s.denied, s.fail_commit = [], False, None
    def scalar(statement, params):
        action = params["action"]
        s.events.append(action)
        return {"protocol": "single-call-host-authority-v1", "store_id": str(s.store),
                "pin_sha256": hashlib.sha256(s.runtime.pin.canonical().encode()).hexdigest(),
                "capability_sha256": hashlib.sha256(params["capability"].encode()).hexdigest(),
                "nonce": params["nonce"], "action": action,
                "status": "recovery" if s.denied else "retired" if action == "retire" else "fresh",
                "activation": "disabled", "dispatch_allowed": False}
    s.db.scalar.side_effect = scalar
    @contextmanager
    def begin():
        yield s.db
        if s.fail_commit is not None:
            raise s.fail_commit
        s.events.append("commit")
    s.engine.begin.side_effect = begin
    return s


def prepare(s):
    r = s.runtime
    owned = m.IndependentSingleCallSession.prepare(
        s.engine, r.pin, r.authority, s.host.allocator, store_id=s.store,
        custody=r.custody, token=r.token, record=r.record, record_sha256=r.digest, **VALUES)
    s.host.host._owners = owned._session._host._owners
    return owned


def test_remote_claim_precedes_runtime_and_retires_after_entire_original_chain(setup):
    s = setup
    owned = prepare(s)
    assert s.events[:2] == ["claim", "commit"]
    def retire_check(statement, params):
        if params["action"] == "retire":
            released(s)
            assert all(owner.closed for owner in s.host.owners.values())
        return original(statement, params)
    original = s.db.scalar.side_effect
    s.db.scalar.side_effect = retire_check
    assert owned.run() == SupervisionResult("published", True)
    assert s.events[-2:] == ["retire", "commit"] and s.host.allocator.allocate.call_count == 3
    assert not owned.close()
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        owned.run()
    released(s)


@pytest.mark.parametrize("reason", ["recovery", "lost_ack", "cancel"])
def test_uncertain_or_restored_claim_touches_no_runtime_lease_or_private_paths(setup, reason):
    s = setup
    s.denied = reason == "recovery"
    s.fail_commit = {"lost_ack": OSError("PRIVATE ACK"), "cancel": KeyboardInterrupt()}.get(reason)
    with pytest.raises(KeyboardInterrupt if reason == "cancel" else ValueError):
        prepare(s)
    assert not s.runtime.opened and not any(path.exists() for path in s.runtime.paths)
    s.host.allocator.allocate.assert_not_called()
    assert s.events.count("claim") == 1 and "retire" not in s.events


@pytest.mark.parametrize("role", ROLES)
def test_independent_recovery_during_allocation_stops_start_and_retires_all(setup, role):
    s = setup
    owned = prepare(s)
    def allocate(name, invocation):
        if name == role:
            s.denied = True
        return True
    s.host.allocator.allocate.side_effect = allocate
    assert owned.run() == SupervisionResult("unavailable", True)
    assert not s.host.owners[role].authorized and s.events[-2:] == ["retire", "commit"]
    released(s)


@pytest.mark.parametrize("fault", [OSError("PRIVATE retire"), KeyboardInterrupt()])
def test_retirement_ack_loss_cannot_report_published_success_or_repeat(setup, fault):
    s = setup
    owned = prepare(s)
    original = s.db.scalar.side_effect
    def execute(statement, params):
        if params["action"] == "retire":
            s.fail_commit = fault
        return original(statement, params)
    s.db.scalar.side_effect = execute
    if isinstance(fault, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            owned.run()
    else:
        assert owned.run() == SupervisionResult("quarantined", False)
    assert s.events.count("retire") == 1 and not owned.close()
    released(s)


@pytest.mark.parametrize("fault", [OSError("PRIVATE prepare"), KeyboardInterrupt()])
def test_host_preparation_fault_retires_transferred_claim_without_second_claim(
    setup, monkeypatch, fault,
):
    s = setup
    monkeypatch.setattr(m.OwnedSingleCallSession, "prepare", Mock(side_effect=fault))
    with pytest.raises(KeyboardInterrupt if isinstance(fault, KeyboardInterrupt) else ValueError):
        prepare(s)
    assert s.events == ["claim", "commit", "retire", "commit"]
    assert not s.runtime.opened


def test_close_without_run_retires_local_owners_then_remote_claim(setup):
    s = setup
    owned = prepare(s)
    assert owned.close() and not owned.close()
    assert s.events[-2:] == ["retire", "commit"]
    s.host.allocator.allocate.assert_not_called()
    released(s)


def test_fork_loss_precedes_inherited_locks_or_owners(setup, monkeypatch):
    s = setup
    owned = prepare(s)
    before = list(s.events)
    monkeypatch.setattr(m, "os", SimpleNamespace(getpid=lambda: os.getpid()+1))
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        owned.run()
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        owned.close()
    assert s.events == before
    monkeypatch.setattr(m, "os", os)
    assert owned.close()
    released(s)


def test_boundary_denial_precedes_remote_claim_and_all_local_material(setup):
    from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
    s, r = setup, setup.runtime
    attempt = OwnedSingleCallBoundary()
    attempt.check = Mock(return_value=False)
    with pytest.raises(ValueError, match=m.ERROR):
        m.IndependentSingleCallSession.prepare(
            s.engine, r.pin, r.authority, s.host.allocator, store_id=s.store,
            custody=r.custody, token=r.token, record=r.record, record_sha256=r.digest,
            attempt=attempt, **VALUES)
    s.engine.begin.assert_not_called()
    assert not r.opened and not s.events
    s.host.allocator.allocate.assert_not_called()
