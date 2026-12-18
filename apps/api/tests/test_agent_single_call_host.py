"""Shared host/supervisor fencing; native allocation is exercised separately."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from single_call_fixtures import call_material

from ciq_api import agent_single_call_host as m
from ciq_api.agent_single_call_launch import WaiterStatus
from ciq_api.agent_single_call_output import CapturedOutput
from ciq_api.agent_single_call_role import NativeInvocation, RoleObservation
from ciq_api.agent_single_call_supervisor import (
    READY,
    ROLES,
    SingleCallSupervisor,
    SupervisionResult,
)


@pytest.fixture
def setup(monkeypatch):
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1",
    })
    events, owners = [], {}
    authority = Mock()
    authority.admit.return_value = "fresh"
    allocator = Mock()
    allocator.allocate.return_value = True

    class Owner:
        def __init__(self, role, *, provider_pin):
            assert provider_pin == (pin if role == "provider" else None)
            self.role, self.incarnation = role, str(ROLES.index(role) + 1) * 32
            self.authorized = self.closed = self.stopped = False
            self.observation = None
            self.fault = None
            owners[role] = self

        def prepare(self):
            # This verifies host ownership is retained before preparation faults.
            assert host._owners[self.role] is self
            events.append(("prepare", self.role))

        def offer(self):
            events.append(("offer", self.role))
            return NativeInvocation(("fixed-native", self.role), (30, 31), 32, 33)

        def allocation_finished(self, *, confirmed):
            events.append(("allocated", self.role, confirmed))

        def receive_bounded(self):
            events.append(("receive", self.role))
            return True

        def authorize(self):
            events.append(("authorize", self.role))
            self.authorized = True

        def observe(self):
            if self.observation is not None:
                return self.observation
            done = "custody" in owners and owners["custody"].authorized
            return RoleObservation(self.incarnation, WaiterStatus(not done, 0 if done else None),
                                   CapturedOutput(READY[self.role], b"", done), done)

        def quiescent(self):
            return self.stopped

        def stop(self):
            events.append(("stop", self.role))
            self.stopped = True
            if self.fault is not None:
                raise self.fault
            return True

        def close(self):
            events.append(("close", self.role))
            self.closed = True

    monkeypatch.setattr(m, "OwnedSingleCallRole", Owner)
    host = m.PreparedSingleCallHost(pin, authority, allocator)
    return SimpleNamespace(host=host, authority=authority, allocator=allocator,
                           owners=owners, events=events, pin=pin)


def test_shared_host_completes_supervisor_then_permanently_refuses_new_coordinator(setup):
    s = setup
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("published", True)
    assert [event[1] for event in s.events if event[0] == "authorize"] == list(ROLES)
    assert [event[1] for event in s.events if event[0] == "stop"] == list(reversed(ROLES))
    assert s.allocator.allocate.call_count == 3
    # Deterministically ready peers require one admitted observation per group,
    # and the original start method already brackets its allocation and gate.
    assert s.authority.admit.call_count == 26
    for call in s.authority.admit.call_args_list:
        assert call.args == (s.pin,)
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    assert s.allocator.allocate.call_count == 3
    assert s.host.close() and all(owner.closed for owner in s.owners.values())
    assert not s.host.close() and not s.host.check()


@pytest.mark.parametrize("stall", [False, True])
def test_original_supervisor_samples_each_bounded_start_checkpoint(setup, monkeypatch, stall):
    from ciq_api import agent_single_call_supervisor as supervisor

    s = setup
    now = [100.0]
    monkeypatch.setattr(supervisor, "monotonic", lambda: now[0])
    monkeypatch.setattr(supervisor, "time", lambda: now[0] + 1000)

    def admit(_pin):
        now[0] += 0.45
        return "fresh"

    s.authority.admit.side_effect = admit
    if stall:
        def allocate(_role, _invocation):
            now[0] += 2.1
            return True
        s.allocator.allocate.side_effect = allocate
    result = SingleCallSupervisor(s.host).run()
    if stall:
        assert result == SupervisionResult("unavailable", True)
        assert not s.owners["receipt"].authorized and s.owners["receipt"].stopped
    else:
        assert result == SupervisionResult("published", True)
        assert all(owner.authorized and owner.stopped for owner in s.owners.values())
        assert now[0] - 100 < supervisor.TOTAL_SECONDS


def test_original_peer_group_has_fresh_brackets_and_terminal_revocation(setup):
    s = setup
    s.host.start("receipt")
    s.host.start("provider")
    s.authority.admit.reset_mock()
    values = s.host.observe_roles(("receipt", "provider"))
    assert tuple(value.stdout for value in values) == (READY["receipt"], READY["provider"])
    assert s.authority.admit.call_count == 2

    original = s.owners["receipt"].observe
    def revoke_during_observation():
        value = original()
        s.authority.admit.return_value = "denied"
        return value
    s.owners["receipt"].observe = revoke_during_observation
    with pytest.raises(ValueError, match=m.ERROR):
        s.host.observe_roles(("receipt", "provider"))
    s.authority.admit.return_value = "fresh"
    assert not s.host.check()
    assert s.host.close()


@pytest.mark.parametrize("mode", ["recovery", "denied", True, 1, None, "fresh "])
def test_uncertain_or_recovered_admission_never_allocates_even_after_later_fresh_claim(setup, mode):
    s = setup
    s.authority.admit.return_value = mode
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    s.authority.admit.return_value = "fresh"
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    s.allocator.allocate.assert_not_called()
    assert not s.owners and s.host.close()


@pytest.mark.parametrize("role", ROLES)
def test_revocation_during_allocation_never_opens_that_original_start_gate(setup, role):
    s = setup
    def allocate(name, invocation):
        assert invocation.argv == ("fixed-native", name)
        if name == role:
            s.authority.admit.return_value = "denied"
        return True
    s.allocator.allocate.side_effect = allocate
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    assert list(s.owners) == list(ROLES[:ROLES.index(role) + 1])
    assert not s.owners[role].authorized and all(owner.stopped for owner in s.owners.values())
    assert s.host.close()


@pytest.mark.parametrize("ack", [False, None, 1, "yes", OSError("PRIVATE ACK"),
                                 KeyboardInterrupt()])
def test_uncertain_allocation_releases_handoff_and_keeps_cleanup_without_start(setup, ack):
    s = setup
    s.allocator.allocate.side_effect = ack if isinstance(ack, BaseException) else None
    s.allocator.allocate.return_value = ack
    if isinstance(ack, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            SingleCallSupervisor(s.host).run()
    else:
        assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    assert ("allocated", "receipt", False) in s.events
    assert not s.owners["receipt"].authorized and s.owners["receipt"].stopped
    assert s.host.close()


def test_authority_revocation_after_original_gate_receive_prevents_start(setup):
    s = setup
    def allocate(role, _invocation):
        def receive():
            s.authority.admit.return_value = "recovery"
            return True
        s.owners[role].receive_bounded = receive
        return True
    s.allocator.allocate.side_effect = allocate
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    assert not s.owners["receipt"].authorized and s.owners["receipt"].stopped
    assert s.host.close()


@pytest.mark.parametrize("phase", ["prepare", "offer", "allocation_finished", "receive_bounded",
                                   "authorize", "observe"])
def test_partial_role_fault_keeps_original_owner_for_supervisor_cleanup(setup, monkeypatch, phase):
    s = setup
    original = m.OwnedSingleCallRole
    def construct(*args, **kwargs):
        owner = original(*args, **kwargs)
        setattr(owner, phase, Mock(side_effect=OSError("PRIVATE partial role fault")))
        return owner
    monkeypatch.setattr(m, "OwnedSingleCallRole", construct)
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    assert list(s.owners) == ["receipt"] and s.owners["receipt"].stopped
    assert s.host.close()


def test_revocation_after_gate_cannot_retract_start_but_fences_delivery_and_cleans(setup):
    s = setup
    def allocate(role, _invocation):
        original = s.owners[role].authorize
        def authorize():
            original()
            s.authority.admit.return_value = "denied"
        s.owners[role].authorize = authorize
        return True
    s.allocator.allocate.side_effect = allocate
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("unavailable", True)
    assert s.owners["receipt"].authorized and s.owners["receipt"].stopped
    assert list(s.owners) == ["receipt"] and s.host.close()


@pytest.mark.parametrize("fault", [OSError("PRIVATE authority"), KeyboardInterrupt()])
def test_authority_fault_is_terminal_redacted_and_does_not_prevent_retirement(setup, fault):
    s = setup
    s.host.start("receipt")
    s.authority.admit.side_effect = fault
    if isinstance(fault, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            s.host.check()
    else:
        assert not s.host.check()
    assert s.host.stop("receipt") and s.host.quiescent("receipt")
    assert s.host.close()


@pytest.mark.parametrize("fault", [OSError("PRIVATE kernel"), KeyboardInterrupt()])
def test_close_attempts_every_original_owner_after_one_stop_fault(setup, fault):
    s = setup
    for role in ROLES:
        s.host.start(role)
    s.owners["custody"].fault = fault
    if isinstance(fault, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            s.host.close()
    else:
        assert not s.host.close()
    assert all(owner.closed and owner.stopped for owner in s.owners.values())
    assert [event[1] for event in s.events if event[0] == "close"] == list(reversed(ROLES))


@pytest.mark.parametrize("fault", [OSError("PRIVATE descriptor"), KeyboardInterrupt()])
def test_close_fault_does_not_skip_other_original_owner_retirements(setup, fault):
    s = setup
    for role in ROLES:
        s.host.start(role)
    s.owners["custody"].close = Mock(side_effect=fault)
    if isinstance(fault, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            s.host.close()
    else:
        assert not s.host.close()
    assert all(owner.stopped for owner in s.owners.values())
    assert s.owners["provider"].closed and s.owners["receipt"].closed
    assert not s.host.check()


def test_supervisor_quarantines_failed_original_cleanup(setup):
    s = setup
    def allocate(role, _invocation):
        if role == "provider":
            s.owners[role].fault = OSError("PRIVATE cleanup")
            raise OSError("PRIVATE allocation")
        return True
    s.allocator.allocate.side_effect = allocate
    assert SingleCallSupervisor(s.host).run() == SupervisionResult("quarantined", False)
    assert all(owner.stopped for owner in s.owners.values())
    assert not s.host.close()


@pytest.mark.parametrize("fault", ["pending-eof", "populated", "failed-exit"])
def test_host_preserves_separate_waiter_eof_and_group_evidence(setup, fault):
    s = setup
    s.host.start("receipt")
    original = RoleObservation(s.owners["receipt"].incarnation, WaiterStatus(False, 0),
                               CapturedOutput(READY["receipt"], b"", True), True)
    if fault == "pending-eof":
        original = replace(original, output=replace(original.output, drained=False))
    elif fault == "populated":
        original = replace(original, quiescent=False)
    else:
        original = replace(original, waiter=WaiterStatus(False, 125))
    s.owners["receipt"].observation = original
    value = s.host.observe("receipt")
    assert value.running == (fault != "failed-exit")
    assert value.exit_code == (125 if fault == "failed-exit" else None)
    assert s.host.close()


@pytest.mark.parametrize("role", ["provider", "custody", "other", None])
def test_invalid_or_out_of_order_start_is_terminal_without_allocation(setup, role):
    s = setup
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        s.host.start(role)
    assert not s.host.check() and not s.owners
    s.allocator.allocate.assert_not_called()
    assert s.host.close()


def test_legacy_or_corrupt_pin_is_refused_before_any_authority_or_allocation(setup):
    s = setup
    for pin in (call_material()[2], s.pin.model_copy(update={"address_ipv4": "127.0.0.1"})):
        with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
            m.PreparedSingleCallHost(pin, s.authority, s.allocator)
    s.authority.admit.assert_not_called()
    s.allocator.allocate.assert_not_called()


def test_enclosed_host_passes_only_original_boundary_to_each_role(setup, monkeypatch):
    from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
    s = setup
    attempt = OwnedSingleCallBoundary()
    attempt.check = Mock(return_value=True)
    constructor = m.OwnedSingleCallRole
    forwarded = []
    def owner(role, *, provider_pin, attempt):
        forwarded.append(attempt)
        return constructor(role, provider_pin=provider_pin)
    monkeypatch.setattr(m, 'OwnedSingleCallRole', owner)
    # Preserve the fixture's original host used to assert ownership transfer.
    s.host._attempt = attempt
    assert SingleCallSupervisor(s.host).run() == SupervisionResult('published', True)
    assert forwarded == [attempt] * 3 and attempt.check.call_count > 3


def test_enclosing_manager_denial_is_terminal_before_allocator(setup):
    from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
    s = setup
    attempt = OwnedSingleCallBoundary()
    attempt.check = Mock(return_value=False)
    s.host._attempt = attempt
    assert not s.host.check()
    attempt.check.return_value = True
    assert not s.host.check()
    s.allocator.allocate.assert_not_called()


@pytest.mark.parametrize("fault", [None, OSError("DUMMY uncertain history"), KeyboardInterrupt()])
def test_serialized_history_barrier_uses_original_receipt_owner_before_observation(setup, fault):
    s = setup
    s.host.start("receipt")
    barrier = Mock()
    events = []
    def poll(owner):
        assert owner is s.owners["receipt"]
        events.append("history")
        if fault is not None:
            raise fault
        return False
    barrier.poll.side_effect = poll
    s.host._receipt_history = barrier
    original = s.owners["receipt"].observe
    s.owners["receipt"].observe = lambda: (events.append("observe"), original())[-1]
    if fault is None:
        s.host.observe("receipt")
        assert events == ["history", "observe"]
    else:
        error = KeyboardInterrupt if isinstance(fault, KeyboardInterrupt) else ValueError
        with pytest.raises(error):
            s.host.observe("receipt")
        assert events == ["history"] and not s.host.check()
    assert s.host.close()
