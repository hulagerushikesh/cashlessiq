"""Private canonical history and commit ordering; no live store or paid services."""

import hashlib
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
import test_agent_single_call_journal as fixtures
from test_agent_single_call_journal import NOW, RAW, USAGE

from ciq_api import agent_single_call_history_store as m
from ciq_api import agent_single_call_recovery as recovery

retained = fixtures.retained


@pytest.fixture
def pin():
    return fixtures.pin.__wrapped__().model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1",
    })


@pytest.fixture
def setup(retained, pin):
    store = uuid4()
    ready = recovery.retain_single_call_history(retained.path.read_bytes(), pin)
    retained.issue(now=NOW)
    issued_image = retained.path.read_bytes()
    issued = recovery.retain_single_call_history(issued_image, pin)
    retained.observe(RAW, provider_run_id="PRIVATE association", usage=USAGE)
    observed = recovery.retain_single_call_history(retained.path.read_bytes(), pin)
    events = []
    head = {**m.expected("single-call-history-head-v1", pin, store), "sequence": 3,
            "record": observed.decode(), "record_sha256": recovery.digest(observed), "fenced": True}
    answer = dict(head)
    db = Mock()
    def scalar(statement, params):
        selector = str(statement).split(".")[-1].split("(")[0]
        events.append(selector)
        assert params["pin"] == pin.canonical() and params["store"] == store
        return answer
    db.scalar.side_effect = scalar
    @contextmanager
    def begin():
        events.append("begin")
        yield db
        events.append("commit")
    engine = Mock()
    engine.begin.side_effect = begin
    return SimpleNamespace(pin=pin, store=store, engine=engine, db=db, events=events,
        answer=answer, head=head, records=(ready, issued, observed), journal=retained,
        issued_image=issued_image)


def deny(call):
    with pytest.raises(ValueError, match="^" + m.ERROR + "$") as caught:
        call()
    assert caught.value.__suppress_context__


def read(s):
    return m.read_latest_single_call_history(s.engine, s.pin, store_id=s.store)


def fence(s):
    return m.fence_single_call_history(s.engine, s.pin, store_id=s.store)


def append(s, index=0):
    previous = None if index == 0 else recovery.digest(s.records[index-1])
    return m.append_single_call_history(s.engine, s.pin, store_id=s.store,
        record=s.records[index], previous_sha256=previous)


def fence_ack(s):
    s.answer.clear()
    s.answer.update(m.expected("single-call-history-fence-v1", s.pin, s.store), fenced=True)


@pytest.mark.parametrize("phase", [0, 1, 2])
def test_append_fixed_selector_complete_ack_only_after_commit(setup, phase):
    s = setup
    s.answer.clear()
    s.answer.update(m.expected("single-call-history-append-v1", s.pin, s.store),
                    sequence=phase+1, record_sha256=recovery.digest(s.records[phase]))
    assert append(s, phase) is None
    statement, params = s.db.scalar.call_args.args
    assert str(statement) == "SELECT ciq_agent_history.append(:pin,:store,:previous,:record)"
    assert params["record"] == s.records[phase].decode()
    assert s.events == ["begin", "append", "commit"]


def test_latest_does_not_accept_caller_selected_digest_and_hides_private_record(setup):
    s = setup
    result = read(s)
    assert result.record == s.records[2] and result.sha256 == recovery.digest(s.records[2])
    assert repr(result) == "RetainedHistoryHead()" and RAW not in result.record
    assert s.events == ["begin", "latest", "commit"]
    assert str(s.db.scalar.call_args.args[0]) == "SELECT ciq_agent_history.latest(:pin,:store)"


def test_fence_fixed_selector_commits_without_reading_any_baseline(setup):
    s = setup
    fence_ack(s)
    assert fence(s) is None
    assert s.events == ["begin", "fence", "commit"]
    assert str(s.db.scalar.call_args.args[0]) == "SELECT ciq_agent_history.fence(:pin,:store)"


@pytest.mark.parametrize("action", [read, fence, append])
@pytest.mark.parametrize("point", ["execute", "commit"])
@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_uncertain_commit_is_not_retried_or_reported_as_success(setup, action, point, failure):
    s = setup
    if action is fence:
        fence_ack(s)
    elif action is append:
        s.answer.clear()
        s.answer.update(m.expected("single-call-history-append-v1", s.pin, s.store),
                        sequence=1, record_sha256=recovery.digest(s.records[0]))
    if point == "execute":
        s.db.scalar.side_effect = failure("PRIVATE error")
    else:
        @contextmanager
        def begin():
            yield s.db
            raise failure("PRIVATE commit")
        s.engine.begin.side_effect = begin
    if failure is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt):
            action(s)
    else:
        deny(lambda: action(s))
    assert s.engine.begin.call_count == s.db.scalar.call_count == 1


@pytest.mark.parametrize("field,value", [
    ("sequence", True), ("sequence", 2), ("sequence", 3.0), ("store_id", str(uuid4())),
    ("pin_sha256", "a"*64), ("record_sha256", "b"*64), ("record", "{}"),
    ("record", "x"*4097), ("record", "\ud800"), ("fenced", False), ("fenced", 1),
    ("activation", "enabled"), ("dispatch_allowed", 0), ("extra", None),
])
def test_stale_malformed_or_coercible_latest_ack_is_refused(setup, field, value):
    s = setup
    s.answer[field] = value
    deny(lambda: read(s))
    assert "commit" not in s.events


@pytest.mark.parametrize("fault", ["dict", "legacy", "corrupt", "store-string", "product-store"])
def test_invalid_scope_never_connects(setup, fault):
    s = setup
    if fault == "dict":
        s.pin = s.pin.model_dump()
    elif fault == "legacy":
        s.pin = fixtures.pin.__wrapped__()
    elif fault == "corrupt":
        s.pin = s.pin.model_copy(update={"address_ipv4": "127.0.0.1"})
    elif fault == "store-string":
        s.store = str(s.store)
    else:
        s.store = s.pin.database_id
    deny(lambda: read(s))
    s.engine.begin.assert_not_called()


@pytest.mark.parametrize("record,previous", [(b"{}", None), (b"x"*4097, None), (b"", "bad")])
def test_invalid_append_never_connects(setup, record, previous):
    s = setup
    deny(lambda: m.append_single_call_history(s.engine, s.pin, store_id=s.store,
        record=record, previous_sha256=previous))
    s.engine.begin.assert_not_called()


def test_remote_fence_then_local_commit_then_latest_then_real_capture(setup, monkeypatch):
    s = setup
    events = []
    product = object()
    def fenced(engine, pin, *, store_id):
        assert (engine, pin, store_id) == (s.engine, s.pin, s.store)
        events.append("independent-commit")
    def quarantine(engine, pin):
        assert engine is product and pin == s.pin
        assert events == ["independent-commit"]
        events.append("product-commit")
    original = m.capture_single_call_history
    def capture(*args, **kwargs):
        assert events == ["independent-commit", "product-commit"]
        assert s.events == ["begin", "latest", "commit"]
        return original(*args, **kwargs)
    monkeypatch.setattr(m, "fence_single_call_history", fenced)
    monkeypatch.setattr(m, "quarantine_single_call", quarantine)
    monkeypatch.setattr(m, "capture_single_call_history", capture)
    # Restore a real older SQLite image after independent observed evidence.
    s.journal.path.write_bytes(s.issued_image)
    fd = os.open(s.journal.directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        result = m.assess_independently_quarantined_single_call(s.engine, product, s.pin,
            store_id=s.store, journal_directory_fd=fd, journal_owner_uid=os.getuid())
    finally:
        os.close(fd)
    assert result == recovery.RecoveryAssessment("quarantined", s.pin.reserved_units)
    assert (hashlib.sha256(s.journal.path.read_bytes()).digest()
            == hashlib.sha256(s.issued_image).digest())


@pytest.mark.parametrize("point", ["independent", "product", "latest"])
@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_recovery_stops_at_uncertain_stage_without_dependent_access(
        setup, monkeypatch, point, failure):
    s = setup
    events = []
    def stage(name):
        def run(*args, **kwargs):
            events.append(name)
            if point == name:
                raise failure("PRIVATE stage")
        return run
    for name, attribute in (("independent", "fence_single_call_history"),
                            ("product", "quarantine_single_call"),
                            ("latest", "read_latest_single_call_history")):
        monkeypatch.setattr(m, attribute, stage(name))
    capture = Mock(side_effect=AssertionError("current history must not open"))
    monkeypatch.setattr(m, "capture_single_call_history", capture)
    with pytest.raises(failure):
        m.assess_independently_quarantined_single_call(s.engine, object(), s.pin,
            store_id=s.store, journal_directory_fd=10, journal_owner_uid=0)
    order = ["independent", "product", "latest"]
    assert events == order[:order.index(point)+1]
    capture.assert_not_called()
