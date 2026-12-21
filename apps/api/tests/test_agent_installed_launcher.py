"""Installed fixed selector joins the real protected ordering; no live identities."""

import os
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_agent_single_call_coordinator import joined as joined
from test_agent_single_call_protected_session import setup as setup

from ciq_api import agent_single_call_installed as m
from ciq_api.agent_single_call_supervisor import SupervisionResult


@pytest.fixture
def installed(joined, monkeypatch):
    s = joined
    s.enrollment = Mock()
    e = s.enrollment
    e.document = {
        "operator": {"unit": "DUMMY original separate operator"},
        "history_ca_pem": "DUMMY CA",
        "witness_ca_pem": "DUMMY CA",
        "iam_ca_pem": "DUMMY CA",
        "runtime": {
            "record_sha256": "a" * 64,
            "revision": "b" * 40,
            "wheel_manifest_sha256": "c" * 64,
            "native_manifest_sha256": "d" * 64,
        },
        "ready_sha256": "e" * 64,
    }
    e.pin, e.history_profiles, e.witness, e.iam = s.pin, s.sql, s.profile, object()
    e.record = b"DUMMY runtime inventory"
    e.load.side_effect = lambda attempt: s.events.append("enrollment")
    e.admit.return_value = "fresh"
    e.journal.return_value = 888
    e.close.side_effect = lambda: s.events.append("close-enrollment")
    s.handoff = Mock()
    s.handoff.connect.side_effect = lambda *args: s.events.append("connect-operator")
    s.handoff.close.side_effect = lambda: s.events.append("close-handoff")
    s.backend = Mock()
    s.backend.close.side_effect = lambda: s.events.append("close-backend")
    s.source = s.backend
    # Only material parsing is isolated here; actual plan validation has its
    # own source tests and Linux native journey. This test exercises composition.
    s.custody = SimpleNamespace(pin=s.pin)
    monkeypatch.setattr(m.SingleCallPlan, "model_validate_json", lambda raw: s.custody)
    s.handoff.exchange.side_effect = lambda *args: (
        s.events.append("private-material"),
        {"custody": {}, "provider_token": "DUMMY-provider-token"},
    )[1]
    monkeypatch.setattr(m, "InstalledEnrollment", lambda: e)
    monkeypatch.setattr(m, "InstalledHandoff", lambda: s.handoff)
    monkeypatch.setattr(m, "DelegatedHistoryCredentialBackend", lambda *a, **kw: s.backend)
    s.launcher = m.InstalledLauncher()
    s.coordinator = m.SingleCallCoordinator(s.launcher.select, selection_owner=s.launcher)
    return s


def test_actual_installed_selector_reads_private_material_after_commit_then_closes_before_boundary(
    installed,
):
    s = installed
    assert not s.enrollment.load.called and not s.handoff.exchange.called
    assert s.coordinator.run() == SupervisionResult("published", True)
    assert s.events[:3] == ["boundary", "enrollment", "connect-operator"]
    assert s.events.index("sql-commit-host") < s.events.index("private-material")
    assert s.events.index("private-material") < s.events.index("close-handoff")
    assert s.events.index("close-handoff") < s.events.index("local-prepare")
    assert s.local_prepare.call_args.kwargs["custody"] is s.custody
    assert s.local_prepare.call_args.kwargs["record"] == s.enrollment.record
    assert s.events[-3:] == ["close-backend", "close-enrollment", "close-boundary"]
    assert s.launcher.close() is False
    assert (
        s.enrollment.close.call_count
        == s.handoff.close.call_count
        == s.backend.close.call_count
        == 1
    )


@pytest.mark.parametrize("fault", ["load", "connect", "private-material", "pin"])
def test_partial_installed_preparation_retires_owned_handles_and_never_retries(installed, fault):
    s = installed
    if fault == "load":
        s.enrollment.load.side_effect = OSError("PRIVATE config")
    elif fault == "connect":
        s.handoff.connect.side_effect = OSError("PRIVATE operator")
    elif fault == "private-material":
        s.handoff.exchange.side_effect = OSError("PRIVATE body")
    else:
        s.custody.pin = s.pin.model_copy(update={"approval_sha256": "f" * 64})
    assert s.coordinator.run().outcome == "quarantined"
    assert s.events[-1] == "close-boundary" and s.enrollment.close.call_count == 1
    if fault in {"load", "connect"}:
        assert not s.handoff.exchange.called
    with pytest.raises(ValueError):
        s.launcher.select(s.attempt)


def test_main_refuses_arguments_before_constructing_selector(monkeypatch):
    factory = Mock(side_effect=AssertionError("must not construct"))
    monkeypatch.setattr(m, "InstalledLauncher", factory)
    monkeypatch.setattr(m.sys, "argv", ["approved-coordinator", "caller-selected-command"])
    assert m.main() == 125 and not factory.called


def test_creator_check_precedes_inherited_cleanup(installed, monkeypatch):
    s = installed
    monkeypatch.setattr(m, "os", SimpleNamespace(getpid=lambda: os.getpid() + 1))
    with pytest.raises(ValueError):
        s.launcher.select(s.attempt)
    with pytest.raises(ValueError):
        s.launcher.close()
    assert not s.enrollment.load.called and not s.enrollment.close.called
