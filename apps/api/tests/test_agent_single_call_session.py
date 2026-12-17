"""Assembly uses actual runtime/lease/input handles; role allocation is synthetic.

Root/platform/mount facts use the existing offline fixture, not Mac privileges.
Independent authority is a dummy fixture, never evidence of off-host custody.
"""

import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_agent_single_call_host import setup as host_setup  # noqa: F401
from test_agent_single_call_inputs import setup as input_setup  # noqa: F401
from test_agent_single_call_runtime import VALUES
from test_agent_single_call_runtime import setup as runtime_setup  # noqa: F401

from ciq_api import agent_single_call_session as m
from ciq_api.agent_single_call_supervisor import ROLES, SupervisionResult


@pytest.fixture
def setup(request, monkeypatch):
    runtime = request.getfixturevalue("runtime_setup")
    import test_agent_single_call_host as host_fixture
    original = host_fixture.call_material
    def material():
        snapshot, config, _pin, body = original()
        return snapshot, config, runtime.pin, body
    monkeypatch.setattr(host_fixture, "call_material", material)
    host = request.getfixturevalue("host_setup")
    return SimpleNamespace(runtime=runtime, host=host)


def prepare(s):
    r = s.runtime
    session = m.OwnedSingleCallSession.prepare(
        r.pin, r.authority, s.host.allocator, custody=r.custody, token=r.token,
        record=r.record, record_sha256=r.digest, **VALUES)
    s.host.host._owners = session._host._owners  # Fixture checks owner transfer before prepare.
    return session


def released(s):
    for descriptor in set(s.runtime.opened):
        with pytest.raises(OSError):
            os.fstat(descriptor)


def test_assembly_retains_actual_runtime_lease_inputs_and_completes_then_releases(setup):
    s = setup
    session = prepare(s)
    assert len(session._owned) == 4 and session._host.check()
    # The actual shared host uses the existing synthetic original-role fixture.
    assert session.run() == SupervisionResult("published", True)
    assert s.host.allocator.allocate.call_count == 3
    assert all(owner.closed and owner.stopped for owner in s.host.owners.values())
    assert session.admit(s.runtime.pin) == "denied" and not session.close()
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        session.run()
    released(s)
    assert all(path.exists() for path in s.runtime.paths)
    assert (s.runtime.root / "run/ciq-agent-host/single-call.lease").exists()
    # Even a new object with later fresh authority cannot adopt old evidence.
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        prepare(s)
    released(s)
    assert s.host.allocator.allocate.call_count == 3


def test_composed_admission_brackets_each_local_proof_without_nested_remote_samples(setup):
    s = setup
    session = prepare(s)
    events = []
    authority = s.runtime.authority.admit
    authority.side_effect = lambda _pin: events.append("remote") or "fresh"
    for name, owner in zip(("runtime", "lease", "inputs"), session._owned[:3], strict=True):
        check = owner._check_local
        def inspect(pin, name=name, check=check):
            events.append(name)
            check(pin)
        owner._check_local = inspect
    try:
        assert session._host.check()
        assert events == ["remote", "runtime", "lease", "inputs", "remote"]
        events.clear()
        authority.side_effect = ["fresh", "denied"]
        assert not session._host.check()
        assert events == ["runtime", "lease", "inputs"]
        authority.side_effect = None
        authority.return_value = "fresh"
        assert not session._host.check()  # The failed final proof permanently fenced it.
    finally:
        session.close()


@pytest.mark.parametrize("index", range(3))
def test_each_composed_local_refusal_terminally_fences_the_session(setup, index):
    s = setup
    session = prepare(s)
    owner = session._owned[index]
    original = owner._check_local
    owner._check_local = Mock(side_effect=ValueError("local proof refused"))
    authority = s.runtime.authority.admit
    authority.reset_mock()
    try:
        assert not session._host.check()
        assert authority.call_count == 1
        owner._check_local = original
        assert not session._host.check()
        assert session.admit(s.runtime.pin) == "denied"
        assert authority.call_count == 1
    finally:
        session.close()


@pytest.mark.parametrize("mode", ["recovery", "denied", None, True, "fresh "])
def test_independent_recovery_or_uncertainty_precedes_runtime_and_private_writes(setup, mode):
    s = setup
    s.runtime.authority.admit.return_value = mode
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        prepare(s)
    assert not s.runtime.opened and not any(path.exists() for path in s.runtime.paths)
    s.host.allocator.allocate.assert_not_called()


@pytest.mark.parametrize("role", ROLES)
def test_recovery_during_real_host_allocation_never_authorizes_start_or_revives(setup, role):
    s = setup
    def allocate(name, _invocation):
        if name == role:
            s.runtime.authority.admit.return_value = "recovery"
        return True
    s.host.allocator.allocate.side_effect = allocate
    session = prepare(s)
    assert session.run() == SupervisionResult("unavailable", True)
    assert not s.host.owners[role].authorized
    s.runtime.authority.admit.return_value = "fresh"
    assert session.admit(s.runtime.pin) == "denied"
    assert session._host.check() is False
    released(s)


@pytest.mark.parametrize("stage", ["runtime", "lease", "inputs", "host", "check"])
@pytest.mark.parametrize("fault", [OSError("PRIVATE fault"), KeyboardInterrupt()])
def test_preparation_failure_retires_only_successfully_transferred_owners_in_reverse(
    setup, monkeypatch, stage, fault,
):
    s = setup
    events, returned = [], []
    for name, component, method in (
        ("runtime", m.OwnedSingleCallRuntime, "prepare"),
        ("lease", m.OwnedSingleCallHostLease, "acquire"),
        ("inputs", m.DeliveredSingleCallInputs, "deliver"),
    ):
        original = getattr(component, method)
        def transfer(*args, name=name, original=original, **kwargs):
            if stage == name:
                raise fault
            owner = original(*args, **kwargs)
            close = owner.close
            def release():
                events.append(name)
                return close()
            owner.close = release
            returned.append(name)
            return owner
        monkeypatch.setattr(component, method, transfer)
    original_host = m.PreparedSingleCallHost
    def host(*args):
        if stage == "host":
            raise fault
        value = original_host(*args)
        if stage == "check":
            value.check = Mock(side_effect=fault)
        close = value.close
        def release():
            events.append("host")
            return close()
        value.close = release
        returned.append("host")
        return value
    monkeypatch.setattr(m, "PreparedSingleCallHost", host)
    with pytest.raises(KeyboardInterrupt if isinstance(fault, KeyboardInterrupt) else ValueError):
        prepare(s)
    assert events == list(reversed(returned))
    s.host.allocator.allocate.assert_not_called()
    released(s)


@pytest.mark.parametrize("index", range(4))
@pytest.mark.parametrize("fault", [OSError("PRIVATE close"), KeyboardInterrupt()])
def test_cleanup_fault_attempts_all_owners_and_cannot_report_success(setup, index, fault):
    s = setup
    session = prepare(s)
    events = []
    for number, owner in enumerate(session._owned):
        original = owner.close
        def release(number=number, original=original):
            events.append(number)
            answer = original()
            if number == index:
                raise fault
            return answer
        owner.close = release
    if isinstance(fault, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            session.run()
    else:
        assert session.run() == SupervisionResult("quarantined", False)
    assert events == [3, 2, 1, 0] and not session.close()
    released(s)


def test_run_cancellation_is_preserved_after_all_owner_releases(setup):
    s = setup
    session = prepare(s)
    s.host.allocator.allocate.side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        session.run()
    assert all(owner.closed and owner.stopped for owner in s.host.owners.values())
    assert session.failure_site is not None and not session.close()
    released(s)


def test_creator_pid_loss_denies_without_touching_inherited_owners(setup, monkeypatch):
    s = setup
    session = prepare(s)
    original_lock = session._lock
    class InheritedLock:
        def __enter__(self):
            raise AssertionError("inherited synchronization used")
        def __exit__(self, *args):
            raise AssertionError("inherited synchronization used")
    session._lock = InheritedLock()
    monkeypatch.setattr(m, "os", SimpleNamespace(getpid=lambda: session._pid + 1))
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        session.run()
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        session.close()
    assert session.admit(s.runtime.pin) == "denied"
    assert session._owned and not s.host.owners
    monkeypatch.setattr(m, "os", os)
    session._lock = original_lock
    assert session.close()
    released(s)


def test_enclosing_manager_denial_precedes_independent_authority_and_runtime(setup):
    from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
    s, r = setup, setup.runtime
    attempt = OwnedSingleCallBoundary()
    attempt.check = Mock(return_value=False)
    with pytest.raises(ValueError, match=m.ERROR):
        m.OwnedSingleCallSession.prepare(
            r.pin, r.authority, s.host.allocator, custody=r.custody, token=r.token,
            record=r.record, record_sha256=r.digest, attempt=attempt, **VALUES)
    r.authority.admit.assert_not_called()
    assert not r.opened
    s.host.allocator.allocate.assert_not_called()


@pytest.mark.parametrize("fail_inputs", [False, True])
def test_bridge_owned_before_v2_delivery_and_closed_after_host_inputs(
    setup, monkeypatch, fail_inputs,
):
    from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
    from ciq_api.agent_single_call_history_bridge import (
        HistoryBridgeBinding,
        OwnedReceiptHistoryBridge,
    )
    s, r, events = setup, setup.runtime, []
    attempt = OwnedSingleCallBoundary()
    attempt.check = Mock(return_value=True)
    bridge = OwnedReceiptHistoryBridge()
    bridge.binding = HistoryBridgeBinding(unit="ciq-single-attempt-"+"a"*32+".service",
        invocation="b"*32, coordinator_pid=os.getpid(), nonce="c"*64, ready_sha256="d"*64)
    bridge.close = Mock(side_effect=lambda: events.append("bridge-close") or False)
    def acquire(*args, **kwargs):
        assert not r.paths[0].exists()
        events.append("bridge-prepare")
        return bridge
    monkeypatch.setattr(OwnedReceiptHistoryBridge, "prepare", acquire)
    deliver = m.DeliveredSingleCallInputs.deliver
    def inputs(*args, **kwargs):
        events.append("inputs-deliver")
        assert kwargs["receipt_history"] is bridge.binding
        if fail_inputs:
            raise OSError("DUMMY input delivery failure")
        value = deliver(*args, **kwargs)
        close = value.close
        value.close = lambda: (events.append("inputs-close"), close())[-1]
        return value
    monkeypatch.setattr(m.DeliveredSingleCallInputs, "deliver", inputs)
    def prepare():
        return m.OwnedSingleCallSession.prepare(r.pin, r.authority, s.host.allocator,
            custody=r.custody, token=r.token, record=r.record, record_sha256=r.digest,
            attempt=attempt, receipt_history={"dummy": True}, **VALUES)
    if fail_inputs:
        with pytest.raises(ValueError):
            prepare()
        assert events == ["bridge-prepare", "inputs-deliver", "bridge-close"]
    else:
        import json
        session = prepare()
        assert len(session._owned) == 5 and session._host._receipt_history is bridge
        assert json.loads(r.paths[0].read_text())["protocol"] == "ciq-single-call-receipt-v2"
        host_close = session._host.close
        session._host.close = lambda: (events.append("host-close"), host_close())[-1]
        assert session.close()
        assert events == ["bridge-prepare", "inputs-deliver", "host-close", "inputs-close",
                          "bridge-close"]
    assert bridge.close.call_count == 1
    s.host.allocator.allocate.assert_not_called()
    released(s)
