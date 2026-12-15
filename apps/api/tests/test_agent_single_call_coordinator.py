"""Actual coordinator/protected assembly, mocked issuance transport and local work."""

import os
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_agent_single_call_protected_session import setup as setup

from ciq_api import agent_single_call_coordinator as m
from ciq_api import agent_single_call_protected_session as protected
from ciq_api.agent_single_call_supervisor import SupervisionResult


@pytest.fixture
def joined(setup, monkeypatch):
    s = setup
    s.source = Mock()
    s.issuer = Mock(side_effect=lambda value: (s.events.append('issue'), 777)[1])
    s.issuer.close.side_effect = lambda: s.events.append('close-issuer')
    def issuer(attempt, **kwargs):
        assert attempt is s.attempt and kwargs['issue'] is s.source
        assert kwargs['pin_sha256'] == s.profile.pin_sha256
        assert kwargs['enrollment_sha256'] == protected.enrollment_digest(s.sql, s.profile)
        assert kwargs['admit']() == 'fresh'
        s.events.append('issuer')
        return s.issuer
    s.issuer_factory = Mock(side_effect=issuer)
    monkeypatch.setattr(protected, 'OwnedHistoryCredentialIssuer', s.issuer_factory)
    def broker(issue):
        assert issue is s.issuer
        s.events.append('broker-owned')
        s.broker = Mock(side_effect=lambda *args: issue({'DUMMY': 'public binding'}))
        s.broker.close.side_effect = lambda: s.events.append('close-broker')
        return s.broker
    monkeypatch.setattr(protected, 'OwnedBrokerAcquisition', broker)
    s.allocator = Mock()
    s.allocator.close.side_effect = lambda: s.events.append('close-allocator')
    monkeypatch.setattr(protected.SupervisedNativeAllocator, 'prepare',
                        lambda attempt: s.allocator)
    s.selection = m.SingleCallSelection(s.pin, s.sql, s.profile, b'DUMMY CA', b'DUMMY CA',
                                       s.source, s.material, s.platform)
    def select(attempt):
        assert attempt is s.attempt and s.events == ['boundary']
        s.events.append('select')
        return s.selection
    s.select = Mock(side_effect=select)
    s.coordinator = m.SingleCallCoordinator(s.select)
    return s


def test_original_boundary_precedes_selection_and_actual_issuer_chain_is_owned(joined):
    s = joined
    assert s.events == [] and not s.select.called
    assert s.coordinator.run() == SupervisionResult('published', True)
    assert s.events[:5] == ['boundary', 'select', 'issuer', 'broker-owned', 'issue']
    assert s.receive.call_args.kwargs['invocation_bound'] is True
    assert s.events.index('sql-commit-host') < s.events.index('material')
    assert s.local_prepare.call_args.args[2] is s.allocator
    assert s.events[-4:] == ['close-broker', 'close-issuer', 'close-allocator', 'close-boundary']
    assert s.events.index('retire') < s.events.index('close-broker')
    assert not s.coordinator._running and s.coordinator._select is None
    with pytest.raises(ValueError, match='^'+m.ERROR+'$'):
        s.coordinator.run()
    assert s.select.call_count == s.issuer.call_count == s.local.run.call_count == 1


@pytest.mark.parametrize('fault', ['select', 'selection-type', 'credential-source',
    'material-factory', 'profile', 'issuer', 'delivery', 'claim', 'material'])
def test_failure_is_quarantined_without_fallback_or_second_selection(joined, fault):
    s = joined
    if fault == 'select':
        s.select.side_effect = OSError('PRIVATE selected enrollment')
    elif fault == 'selection-type':
        s.select.side_effect = lambda _: {'PRIVATE': 'not an admitted selection'}
    elif fault in {'credential-source', 'material-factory'}:
        s.selection = replace(s.selection, **{fault.replace('-', '_'): None})
    elif fault == 'profile':
        s.selection = replace(s.selection, witness_profile=replace(s.profile, pin_sha256='f'*64))
    elif fault == 'issuer':
        s.issuer_factory.side_effect = OSError('PRIVATE issuer')
    elif fault == 'delivery':
        s.issuer.side_effect = OSError('PRIVATE broker')
    elif fault == 'claim':
        s.fault = 'claim'
    else:
        s.material.side_effect = OSError('PRIVATE material')
    assert s.coordinator.run() == SupervisionResult('quarantined', False)
    assert s.events[-1] == 'close-boundary'
    assert not s.local.run.called and not s.coordinator._running
    assert s.coordinator._select is None
    with pytest.raises(ValueError):
        s.coordinator.run()
    assert s.select.call_count == 1
    if fault in {'select', 'selection-type', 'credential-source', 'material-factory', 'profile'}:
        assert not s.issuer_factory.called


@pytest.mark.parametrize('stage', ['select', 'issue', 'material', 'close-issuer'])
def test_cancellation_survives_with_reverse_cleanup_and_boundary_last(joined, stage):
    s = joined
    if stage == 'select':
        s.select.side_effect = KeyboardInterrupt()
    elif stage == 'issue':
        s.issuer.side_effect = KeyboardInterrupt()
    elif stage == 'material':
        s.material.side_effect = KeyboardInterrupt()
    else:
        s.issuer.close.side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        s.coordinator.run()
    assert s.events[-1] == 'close-boundary' and not s.coordinator._running
    with pytest.raises(ValueError):
        s.coordinator.run()
    assert s.select.call_count == 1


def test_recovered_platform_cannot_be_admitted_by_coordinator(joined):
    s = joined
    s.platform.admit.return_value = 'recovery'
    assert s.coordinator.run() == SupervisionResult('quarantined', False)
    assert not s.issuer.called and not s.material.called
    assert s.events[-1] == 'close-boundary'


def test_fork_and_unused_close_never_invoke_selection_or_original_boundary(joined, monkeypatch):
    s = joined
    monkeypatch.setattr(m, 'os', SimpleNamespace(getpid=lambda: os.getpid()+1))
    with pytest.raises(ValueError):
        s.coordinator.run()
    with pytest.raises(ValueError):
        s.coordinator.close()
    assert not s.events and not s.select.called
    monkeypatch.setattr(m, 'os', os)
    assert s.coordinator.close() is False
    with pytest.raises(ValueError):
        s.coordinator.run()
    assert not s.events and not s.select.called


def test_selector_cannot_override_original_boundary_or_allocator(joined):
    assert 'attempt' not in joined.selection.arguments()
    assert 'allocator' not in joined.selection.arguments()
    assert 'acquire_credentials' not in joined.selection.arguments()


@pytest.mark.parametrize('cancel,cleanup', [(True, True), (True, 'error'),
                                         (False, 'cancel'), (False, False)])
def test_prepared_owner_is_closed_even_when_run_never_enters_its_cleanup(
    monkeypatch, cancel, cleanup,
):
    owner = protected.ProtectedSingleCallSession()
    owner.run = Mock(side_effect=KeyboardInterrupt() if cancel else OSError('PRIVATE'))
    def close():
        owner._closed = True
        if cleanup == 'error':
            raise OSError('PRIVATE close')
        if cleanup == 'cancel':
            raise KeyboardInterrupt()
        return cleanup
    owner.close = Mock(side_effect=close)
    monkeypatch.setattr(protected.ProtectedSingleCallSession, 'prepare_selected',
                        Mock(return_value=owner))
    coordinator = m.SingleCallCoordinator(Mock())
    if cancel or cleanup == 'cancel':
        with pytest.raises(KeyboardInterrupt):
            coordinator.run()
    else:
        assert coordinator.run() == SupervisionResult('quarantined', False)
    owner.close.assert_called_once()
    assert not coordinator._running
