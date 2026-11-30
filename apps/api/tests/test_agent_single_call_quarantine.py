"""Recovery operator ordering and uncertain commit, without a database/server."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from single_call_fixtures import call_material

from ciq_api import agent_single_call_quarantine as m
from ciq_api.agent_single_call_recovery import RecoveryAssessment


@pytest.fixture
def setup():
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1",
    })
    events = []
    answer = {"protocol": "single-call-sql-quarantine-v1", "pin": pin.canonical(),
              "activation": "disabled", "dispatch_allowed": False, "quarantined": True}
    connection = Mock()
    def scalar(statement, params):
        events.append("deny")
        assert str(statement) == "SELECT ciq_agent_single_call.quarantine(:pin)"
        assert params == {"pin": pin.canonical()}
        return answer
    connection.scalar.side_effect = scalar
    @contextmanager
    def begin():
        events.append("begin")
        yield connection
        events.append("commit")
    engine = Mock()
    engine.begin.side_effect = begin
    return pin, engine, connection, answer, events


def assess(s):
    return m.assess_quarantined_single_call(s[1], s[0], journal_directory_fd=10,
        retained_directory_fd=11, journal_owner_uid=53003, retained_owner_uid=0,
        retained_sha256="a" * 64)


@pytest.mark.parametrize("outcome", ["held", "quarantined"])
def test_history_assessment_runs_only_after_successful_sql_commit(setup, monkeypatch, outcome):
    pin, _engine, _db, _answer, events = setup
    def history(*args, **kwargs):
        events.append("assess")
        assert events == ["begin", "deny", "commit", "assess"]
        assert args == (10, 11) and kwargs["pin"] == pin
        return RecoveryAssessment(outcome, pin.reserved_units)
    monkeypatch.setattr(m, "assess_single_call_files", history)
    result = assess(setup)
    assert result.outcome == outcome and result.dispatch_allowed is False
    assert result.activation == "disabled" and result.uncertain_units == pin.reserved_units


@pytest.mark.parametrize("failure", [ValueError("PRIVATE baseline"), KeyboardInterrupt()])
def test_invalid_or_cancelled_history_does_not_undo_prior_quarantine(setup, monkeypatch, failure):
    events = setup[-1]
    def history(*args, **kwargs):
        assert events == ["begin", "deny", "commit"]
        raise failure
    monkeypatch.setattr(m, "assess_single_call_files", history)
    with pytest.raises(type(failure)):
        assess(setup)
    assert events == ["begin", "deny", "commit"]


@pytest.mark.parametrize("point", ["execute", "commit"])
@pytest.mark.parametrize("failure", [OSError("PRIVATE lost ACK"), KeyboardInterrupt()])
def test_uncertain_sql_never_reads_history_or_retries(setup, monkeypatch, point, failure):
    _pin, engine, db, _answer, events = setup
    if point == "execute":
        db.scalar.side_effect = failure
    else:
        @contextmanager
        def begin():
            yield db
            events.append("commit-uncertain")
            raise failure
        engine.begin.side_effect = begin
    monkeypatch.setattr(m, "assess_single_call_files", Mock(side_effect=AssertionError("read")))
    with pytest.raises(KeyboardInterrupt if isinstance(failure, KeyboardInterrupt) else ValueError):
        assess(setup)
    assert db.scalar.call_count == 1 and engine.begin.call_count == 1


@pytest.mark.parametrize("field,value", [
    ("pin", "{}"), ("protocol", "other"), ("activation", "enabled"),
    ("dispatch_allowed", True), ("dispatch_allowed", 0), ("quarantined", 1),
    ("quarantined", False), ("extra", True),
])
def test_invalid_sql_ack_never_commits_or_assesses(setup, monkeypatch, field, value):
    setup[3][field] = value
    history = Mock()
    monkeypatch.setattr(m, "assess_single_call_files", history)
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        assess(setup)
    assert "commit" not in setup[-1]
    history.assert_not_called()


@pytest.mark.parametrize("kind", ["dict", "legacy", "corrupt"])
def test_invalid_pin_precedes_engine_access(setup, kind):
    pin, engine, *_ = setup
    if kind == "dict":
        pin = pin.model_dump()
    elif kind == "legacy":
        pin = call_material()[2]
    else:
        pin = pin.model_copy(update={"address_ipv4": "127.0.0.1"})
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        m.quarantine_single_call(engine, pin)
    engine.begin.assert_not_called()
