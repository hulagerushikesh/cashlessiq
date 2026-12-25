from unittest.mock import Mock

from ciq_api.agent_coordinator_diagnostic import (
    capture_refusal,
    remember_late_start,
    remember_refusal,
)
from ciq_api.agent_history_witness import WitnessHead


def test_first_reviewed_coordinate_survives_suppressed_errors_without_values(monkeypatch):
    import syslog

    send = Mock()
    monkeypatch.setattr(syslog, "syslog", send)
    with capture_refusal() as refusal:
        try:
            try:
                WitnessHead.parse({"PRIVATE-secret": True})
            except Exception:
                raise ValueError("PRIVATE fault") from None
        except Exception as error:
            remember_refusal(error)
        original = refusal.location
        assert original.startswith("agent_history_witness:")
        remember_refusal(ValueError("PRIVATE cleanup"))
        assert refusal.location == original
        refusal.report()
    send.assert_called_once_with(syslog.LOG_NOTICE, "ciq_agent_coordinator_refusal " + original)
    with capture_refusal() as next_attempt:
        assert next_attempt.location is None


def test_unavailable_local_journal_cannot_change_control_flow(monkeypatch):
    import syslog

    monkeypatch.setattr(syslog, "syslog", Mock(side_effect=OSError("PRIVATE")))
    with capture_refusal() as refusal:
        refusal.report()
        assert refusal.location is None


def test_late_start_adds_only_the_fixed_role_state_and_numbers(monkeypatch):
    import syslog

    send = Mock()
    monkeypatch.setattr(syslog, "syslog", send)
    remember_late_start("receipt", False, 3.1, 4)  # No capture: nothing to keep.
    with capture_refusal() as refusal:
        remember_late_start("PRIVATE", False, 3.1, 4)
        assert refusal.late_start is None
        remember_late_start("provider", False, 3.1204, 4)
        remember_late_start("receipt", True, 9.0, 1)  # The first late role is kept.
        refusal.report()
    send.assert_called_once_with(
        syslog.LOG_NOTICE,
        "ciq_agent_coordinator_refusal unconfirmed provider waiting 3120ms 4checks")
