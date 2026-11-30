"""Original ownership composition, uncertain handoffs and cleanup ordering."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from single_call_fixtures import call_material

from ciq_api import agent_single_call_role as m
from ciq_api.agent_single_call_launch import WaiterStatus
from ciq_api.agent_single_call_output import CapturedOutput


@pytest.fixture
def owners(monkeypatch):
    events = []
    group, launch, output = Mock(), Mock(), Mock()
    group.take_descriptor.return_value = 30
    group.resource_limited.return_value = group.quiescent.return_value = True
    group.stop.side_effect = lambda: events.append("group-stop") or True
    launch.take_descriptor.return_value = 31
    launch.receive.return_value = True
    launch.observe.return_value = WaiterStatus(False, 0)
    launch.reap.side_effect = lambda: events.append("waiter-reap") or WaiterStatus(False, 0)
    launch.terminate.side_effect = lambda: events.append("waiter-kill")
    output.take_writers.return_value = (32, 33)
    output.observe.return_value = CapturedOutput(m.READY["custody"], b"", True)
    monkeypatch.setattr(m, "OwnedSingleCallCgroup", Mock(return_value=group))
    monkeypatch.setattr(m, "OwnedSingleCallLaunch", Mock(return_value=launch))
    monkeypatch.setattr(m, "OwnedSingleCallOutput", Mock(return_value=output))
    monkeypatch.setattr(m, "sleep", lambda _: None)
    return SimpleNamespace(group=group, launch=launch, output=output, events=events)


def offered(owners, *, confirmed=True):
    role = m.OwnedSingleCallRole("custody")
    role.prepare()
    invocation = role.offer()
    role.allocation_finished(confirmed=confirmed)
    return role, invocation


def test_one_fixed_private_handoff_joins_original_waiter_eof_and_group(owners):
    role, invocation = offered(owners)
    assert invocation.argv == (m.BINARY, "custody", "30", "31")
    assert invocation.pass_fds == (30, 31)
    assert (invocation.stdout, invocation.stderr) == (32, 33)
    assert repr(invocation) == "NativeInvocation()"
    owners.launch.release_descriptor.assert_called_once()
    owners.output.release_writers.assert_called_once()
    assert role.receive()
    role.authorize()
    owners.launch.authorize.assert_called_once_with(provider_pin=None)
    result = role.observe()
    assert result.incarnation == role.incarnation and result.completed
    assert role.stop() and role.stop()
    assert role.collected_status == WaiterStatus(False, 0)
    assert owners.events == ["group-stop", "waiter-reap"]
    role.close()
    for owner in (owners.group, owners.launch, owners.output):
        owner.close.assert_called_once()


@pytest.mark.parametrize("method", ["prepare", "offer", "allocation_finished", "authorize"])
def test_handoff_and_authorization_are_one_shot(owners, method):
    role, _ = offered(owners)
    role.authorize()
    with pytest.raises(ValueError, match=m.ERROR):
        getattr(role, method)(**({"confirmed": True} if method == "allocation_finished" else {}))
    assert role.stop()


def test_lost_creation_ack_recovers_original_waiter_but_never_sends_start(owners):
    role, _ = offered(owners, confirmed=False)
    assert role.receive()
    with pytest.raises(ValueError, match=m.ERROR):
        role.authorize()
    owners.launch.authorize.assert_not_called()
    assert role.stop()


@pytest.mark.parametrize("owner_name", ["launch", "output"])
@pytest.mark.parametrize("cancel", [False, True])
def test_uncertain_handoff_closes_both_owners_and_prevents_start(owners, owner_name, cancel):
    role = m.OwnedSingleCallRole("custody")
    role.prepare()
    role.offer()
    owner = getattr(owners, owner_name)
    method = owner.release_descriptor if owner_name == "launch" else owner.release_writers
    method.side_effect = KeyboardInterrupt() if cancel else OSError("PRIVATE input")
    with pytest.raises(KeyboardInterrupt if cancel else ValueError):
        role.allocation_finished(confirmed=True)
    owners.launch.release_descriptor.assert_called_once()
    owners.output.release_writers.assert_called_once()
    with pytest.raises(ValueError):
        role.authorize()
    assert role.stop()


@pytest.mark.parametrize("fault", ["policy", "population", "start-send"])
def test_prestart_fault_is_terminal_but_cleanup_still_uses_original_handles(owners, fault):
    role, _ = offered(owners)
    if fault == "policy":
        owners.group.resource_limited.return_value = False
    elif fault == "population":
        owners.group.quiescent.return_value = False
    else:
        owners.launch.authorize.side_effect = OSError("PRIVATE lost START ACK")
    with pytest.raises(ValueError, match=m.ERROR):
        role.authorize()
    with pytest.raises(ValueError):
        role.authorize()
    if fault != "start-send":
        owners.launch.authorize.assert_not_called()
    owners.group.quiescent.return_value = True
    assert role.stop()


@pytest.mark.parametrize("fault", ["no-eof", "running", "populated", "bad-exit"])
def test_completion_needs_zero_exit_both_eofs_and_original_quiet_group(owners, fault):
    role, _ = offered(owners)
    role.authorize()
    if fault == "no-eof":
        owners.output.observe.return_value = CapturedOutput(m.READY["custody"], b"", False)
    elif fault == "running":
        owners.launch.observe.return_value = WaiterStatus(True, None)
    elif fault == "bad-exit":
        owners.launch.observe.return_value = WaiterStatus(False, 125)
    else:
        owners.group.quiescent.return_value = False
    assert not role.observe().completed


def test_waiter_signal_and_collection_only_after_original_group_retirement(owners):
    role, _ = offered(owners)
    owners.launch.observe.side_effect = [WaiterStatus(True, None), WaiterStatus(False, 137)]
    assert role.stop()
    assert owners.events == ["group-stop", "waiter-kill", "waiter-reap"]


@pytest.mark.parametrize("fault", ["kill-write", "not-quiet"])
def test_failed_group_cleanup_never_kills_waiter_or_claims_clean(owners, fault):
    role, _ = offered(owners)
    if fault == "kill-write":
        owners.group.stop.return_value = False
        owners.group.stop.side_effect = None
    else:
        owners.group.quiescent.return_value = False
    assert not role.stop() and not role.stop()
    owners.launch.terminate.assert_not_called()
    owners.launch.reap.assert_not_called()
    owners.group.stop.assert_called_once()


@pytest.mark.parametrize("fault", ["missing-pidfd", "uncertain-reap", "clock"])
def test_unowned_or_uncertain_waiter_cannot_be_replaced_or_retried(owners, monkeypatch, fault):
    role, _ = offered(owners)
    if fault == "missing-pidfd":
        owners.launch.receive.side_effect = ValueError("missing")
        owners.launch.observe.side_effect = ValueError("unowned")
    elif fault == "uncertain-reap":
        owners.launch.reap.side_effect = OSError("PRIVATE lost reap ACK")
    else:
        monkeypatch.setattr(m, "monotonic", lambda: float("nan"))
    assert not role.stop() and not role.stop()
    assert owners.group.stop.call_count == 1
    assert owners.launch.reap.call_count <= 1
    assert role.collected_status is None


def test_cancellation_during_receive_still_retires_original_group_and_waiter(owners):
    role, _ = offered(owners)
    owners.launch.receive.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        role.stop()
    assert owners.events == ["group-stop", "waiter-reap"]
    assert role.stop()


@pytest.mark.parametrize("role_name", ["receipt", "custody", "provider"])
def test_only_provider_accepts_exact_validated_full_v2_pin(owners, role_name):
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1",
    })
    role = m.OwnedSingleCallRole(role_name, provider_pin=pin if role_name == "provider" else None)
    role.prepare()
    role.offer()
    role.allocation_finished(confirmed=True)
    role.authorize()
    owners.launch.authorize.assert_called_once_with(
        provider_pin=pin if role_name == "provider" else None)
    with pytest.raises(ValueError, match=m.ERROR):
        m.OwnedSingleCallRole(role_name, provider_pin=None if role_name == "provider" else pin)


def test_corrupted_provider_pin_denied_before_any_resource_preparation(owners):
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "127.0.0.1",
    })
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        m.OwnedSingleCallRole("provider", provider_pin=pin)
    owners.group.prepare.assert_not_called()


@pytest.mark.parametrize("owner_name", ["group", "output", "launch"])
def test_preparation_fault_retains_all_owners_and_never_exports_invocation(owners, owner_name):
    role = m.OwnedSingleCallRole("custody")
    getattr(owners, owner_name).prepare.side_effect = OSError("PRIVATE preparation")
    with pytest.raises(ValueError, match=m.ERROR):
        role.prepare()
    with pytest.raises(ValueError):
        role.offer()
    assert role.stop()
    owners.launch.reap.assert_not_called()
    role.close()


def test_completion_poll_refuses_late_or_nonfinite_clock_even_after_true_predicate(monkeypatch):
    samples = iter([1.0, 1.0, 2.1])
    monkeypatch.setattr(m, "monotonic", lambda: next(samples))
    with pytest.raises(ValueError, match=m.ERROR):
        m.OwnedSingleCallRole._poll(lambda: True)


@pytest.mark.parametrize("confirmed", [None, 0, 1, "yes"])
def test_invalid_allocation_ack_releases_handoffs_but_cannot_start(owners, confirmed):
    role = m.OwnedSingleCallRole("custody")
    role.prepare()
    role.offer()
    with pytest.raises(ValueError, match=m.ERROR):
        role.allocation_finished(confirmed=confirmed)
    owners.launch.release_descriptor.assert_called_once()
    owners.output.release_writers.assert_called_once()
    with pytest.raises(ValueError):
        role.authorize()
    assert role.stop()


@pytest.mark.parametrize("owner_name", ["group", "launch", "output"])
def test_all_descriptor_owners_are_closed_despite_one_close_failure(owners, owner_name):
    role, _ = offered(owners)
    getattr(owners, owner_name).close.side_effect = OSError("PRIVATE close failure")
    with pytest.raises(OSError):
        role.close()
    for owner in (owners.group, owners.launch, owners.output):
        owner.close.assert_called_once()
    with pytest.raises(ValueError):
        role.authorize()


@pytest.mark.parametrize("fault", ["output", "policy", "waiter"])
def test_observation_error_is_redacted_terminal_and_does_not_block_cleanup(owners, fault):
    role, _ = offered(owners)
    role.authorize()
    if fault == "output":
        owners.output.observe.side_effect = ValueError("PRIVATE diagnostic")
    elif fault == "policy":
        owners.group.resource_limited.return_value = False
    else:
        owners.launch.observe.side_effect = OSError("PRIVATE waiter failure")
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        role.observe()
    owners.launch.observe.side_effect = None
    with pytest.raises(ValueError):
        role.observe()
    assert role.stop()


def test_unfinished_allocator_handoff_is_closed_as_uncertain_before_cleanup(owners):
    role = m.OwnedSingleCallRole("custody")
    role.prepare()
    role.offer()
    assert role.stop()
    owners.launch.release_descriptor.assert_called_once()
    owners.output.release_writers.assert_called_once()
    owners.launch.authorize.assert_not_called()


def test_frozen_clock_still_limits_cleanup_poll_iterations(monkeypatch):
    monkeypatch.setattr(m, "monotonic", lambda: 1.0)
    monkeypatch.setattr(m, "sleep", lambda _: None)
    ready = Mock(return_value=False)
    assert not m.OwnedSingleCallRole._poll(ready)
    assert ready.call_count == 51


def test_public_original_gate_poll_and_quiet_observation_keep_fixed_owner(owners):
    role, _ = offered(owners)
    owners.launch.receive.side_effect = [False, True]
    assert role.receive_bounded() and owners.launch.receive.call_count == 2
    assert role.quiescent()
    owners.group.quiescent.return_value = False
    assert not role.quiescent()
    role.close()
    with pytest.raises(ValueError):
        role.quiescent()
