"""Ordering, ambiguity and original ownership without any network/database."""

import hashlib
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from history_witness_fixture import ConditionalWitness
from single_call_fixtures import call_material

from ciq_api import agent_history_witness as m
from ciq_api import agent_single_call_history_store as history

STATEMENT = "SELECT ciq_agent_history.fence(:pin,:store)"


@pytest.fixture
def setup():
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1"})
    store = uuid4()
    head = m.WitnessHead(store, hashlib.sha256(pin.canonical().encode()).hexdigest(),
                         0, "a"*64, "b"*64)
    witness = ConditionalWitness(head)
    events = witness.events
    s = SimpleNamespace(pin=pin, store=store, witness=witness, events=events,
                        fault=None, head=head, calls=[])
    def scalar(statement, params):
        s.calls.append(str(statement))
        command = str(statement).split(".")[-1].split("(")[0]
        events.append(command)
        if s.fault == command:
            raise OSError("PRIVATE SQL failure")
        if command == "fence":
            return "answer"
        final = command == "checkpoint_close"
        return {"protocol": "single-call-history-checkpoint-v1", "store_id": str(store),
                "pin_sha256": head.pin_sha256, "sequence": int(final),
                "epoch": params["next"] if final else head.epoch,
                "state_sha256": "c"*64 if final else head.state_sha256,
                "activation": "disabled", "dispatch_allowed": False}
    @contextmanager
    def begin():
        events.append("begin")
        if s.fault == "begin":
            raise OSError("PRIVATE connect failure")
        yield SimpleNamespace(scalar=scalar)
        events.append("commit")
        if s.fault == "commit":
            raise OSError("PRIVATE lost SQL commit ACK")
    s.raw = SimpleNamespace(begin=begin)
    s.engine = m.WitnessedHistoryEngine(s.raw, witness, pin, store_id=store, channel="recovery")
    s.params = {"pin": pin.canonical(), "store": store}
    return s


def run(s, validate=lambda answer: answer):
    return history.command(s.engine, STATEMENT, s.params, validate)


def test_both_commits_precede_return_and_exact_sql_scoped_cursor(setup):
    s = setup
    assert run(s) == "answer"
    assert s.events == ["read", "pending", "begin", "checkpoint_open", "fence",
                        "checkpoint_close", "commit", "ready"]
    head = s.witness.current.head
    assert head.status == "ready" and head.sequence == 1 and head.epoch != s.head.epoch
    assert head.state_sha256 == "c"*64 and head.reservation is None


def shared_cursor_fixture(s):
    """Independent changing SQL checkpoint, shared original conditional versions."""
    sql_state = {"sequence": 0, "epoch": s.head.epoch, "state_sha256": s.head.state_sha256}

    @contextmanager
    def begin():
        s.events.append("begin")
        next_state = None

        def scalar(statement, params):
            nonlocal next_state
            name = str(statement).split(".")[-1].split("(")[0]
            s.events.append(name)
            if name == "checkpoint_open":
                state = sql_state
            elif name == "checkpoint_close":
                next_state = {"sequence": sql_state["sequence"] + 1,
                              "epoch": params["next"], "state_sha256": "c"*64}
                state = next_state
            else:
                return "answer"
            return {"protocol": "single-call-history-checkpoint-v1",
                    "store_id": str(s.store), "pin_sha256": s.head.pin_sha256,
                    **state, "activation": "disabled", "dispatch_allowed": False}

        yield SimpleNamespace(scalar=scalar)
        s.events.append("commit")
        sql_state.update(next_state)

    cursor = m.OriginalWitnessCursor(s.witness, s.pin, store_id=s.store)
    host = m.WitnessedHistoryEngine(SimpleNamespace(begin=begin), s.witness, s.pin,
                                   store_id=s.store, channel="host", cursor=cursor)
    recovery = m.WitnessedHistoryEngine(SimpleNamespace(begin=begin), s.witness, s.pin,
                                       store_id=s.store, channel="recovery", cursor=cursor)
    statement = "SELECT ciq_agent_history.host(:pin,:store,:capability,:nonce,:action)"
    return host, recovery, statement, sql_state


def test_shared_acknowledged_cursor_uses_live_cas_before_each_channel(setup):
    s = setup
    host, recovery, statement, _ = shared_cursor_fixture(s)
    assert host.command(statement, s.params, lambda answer: answer) == "answer"
    assert recovery.command(STATEMENT, s.params, lambda answer: answer) == "answer"
    assert s.events == ["read", "pending", "begin", "checkpoint_open", "host",
        "checkpoint_close", "commit", "ready", "pending", "begin", "checkpoint_open", "fence",
        "checkpoint_close", "commit", "ready"]
    assert s.witness.current.head.sequence == 2


@pytest.mark.parametrize("change", ["denied", "metadata-only"])
def test_shared_cursor_cannot_bypass_concurrent_outside_change(setup, change):
    s = setup
    host, recovery, statement, _ = shared_cursor_fixture(s)
    host.command(statement, s.params, lambda answer: answer)
    if change == "denied":
        m.deny_history_witness(s.witness)
    else:
        s.witness.current = replace(s.witness.current, metageneration=2)
    s.events.clear()
    with pytest.raises(ValueError, match=m.ERROR):
        recovery.command(STATEMENT, s.params, lambda answer: answer)
    assert s.events == ["pending"]  # No SQL and no fresh-head fallback.
    with pytest.raises(ValueError, match=m.ERROR):
        host.command(statement, s.params, lambda answer: answer)
    assert s.events == ["pending"]


def test_shared_cursor_still_fences_independent_sql_rollback(setup):
    s = setup
    host, recovery, statement, sql_state = shared_cursor_fixture(s)
    host.command(statement, s.params, lambda answer: answer)
    sql_state.update(sequence=0, epoch=s.head.epoch, state_sha256=s.head.state_sha256)
    s.events.clear()
    with pytest.raises(ValueError, match=m.ERROR):
        recovery.command(STATEMENT, s.params, lambda answer: answer)
    assert s.events == ["pending", "begin", "checkpoint_open"]
    assert s.witness.current.head.status == "pending"


def test_shared_cursor_lost_completion_ack_fences_all_channels(setup):
    s = setup
    host, recovery, statement, _ = shared_cursor_fixture(s)
    s.witness.fault = "after-ready"
    with pytest.raises(ValueError, match=m.ERROR):
        host.command(statement, s.params, lambda answer: answer)
    assert s.witness.current.head.status == "ready"
    before = list(s.events)
    with pytest.raises(ValueError, match=m.ERROR):
        recovery.command(STATEMENT, s.params, lambda answer: answer)
    assert s.events == before


@pytest.mark.parametrize("stage", [
    "begin", "checkpoint_open", "fence", "checkpoint_close", "commit"])
def test_any_sql_uncertainty_leaves_pending_and_owner_terminal(setup, stage):
    s = setup
    s.fault = stage
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    assert s.witness.current.head.status == "pending"
    before = list(s.events)
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    assert s.events == before
    other = m.WitnessedHistoryEngine(s.raw, s.witness, s.pin, store_id=s.store, channel="recovery")
    with pytest.raises(ValueError, match=m.ERROR):
        other.command(STATEMENT, s.params, lambda x: x)
    assert s.events == [*before, "read"]


@pytest.mark.parametrize("fault,status,sql", [
    ("read", "ready", False), ("before-pending", "ready", False),
    ("after-pending", "pending", False), ("before-ready", "pending", True),
    ("after-ready", "ready", True),
])
def test_witness_ack_loss_never_returns_or_retries(setup, fault, status, sql):
    s = setup
    s.witness.fault = fault
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    assert s.witness.current.head.status == status
    assert ("begin" in s.events) == sql
    assert s.events.count("pending") <= 1 and s.events.count("ready") <= 1


def test_state_mismatch_fences_before_application_command(setup):
    s = setup
    s.witness.current = replace(s.witness.current,
                                head=replace(s.head, state_sha256="e"*64))
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    assert "fence" not in s.events and s.witness.current.head.status == "pending"


@pytest.mark.parametrize("status", ["pending", "denied"])
def test_nonready_outside_head_precedes_all_database_access(setup, status):
    s = setup
    head = replace(s.head, status=status, reservation="d"*64 if status == "pending" else None)
    s.witness.current = replace(s.witness.current, head=head)
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    assert s.events == ["read"]


def test_current_operator_denial_survives_database_reconstruction(setup):
    s = setup
    m.deny_history_witness(s.witness)
    assert s.witness.current.head.status == "denied"
    s.events.clear()
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    assert s.events == ["read"]


def test_cancellation_preserved_pending_and_no_completion(setup):
    s = setup
    with pytest.raises(KeyboardInterrupt):
        run(s, lambda _: (_ for _ in ()).throw(KeyboardInterrupt()))
    assert s.witness.current.head.status == "pending" and "ready" not in s.events


def test_fork_denied_before_witness_or_engine(setup, monkeypatch):
    s = setup
    monkeypatch.setattr(m.os, "getpid", lambda: s.engine._pid+1)
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    with pytest.raises(ValueError, match=m.ERROR):
        s.engine.close()
    assert s.events == []


@pytest.mark.parametrize("change", ["statement", "store", "pin", "channel"])
def test_scope_or_channel_mismatch_before_witness(setup, change):
    s = setup
    statement = STATEMENT
    if change == "statement":
        statement = "SELECT 1"
    elif change == "channel":
        s.engine._channel = "writer"
    else:
        s.params[change] = uuid4() if change == "store" else "{}"
    with pytest.raises(ValueError, match=m.ERROR):
        s.engine.command(statement, s.params, lambda x: x)
    assert s.events == []


def test_unconfirmed_pending_ack_is_not_database_permission(setup):
    s = setup
    s.witness.replace = Mock(return_value=m.VersionedWitnessHead(1, s.head))
    with pytest.raises(ValueError, match=m.ERROR):
        run(s)
    assert s.events == ["read"]


def test_witness_documents_strict_and_private(setup):
    head = setup.head
    assert m.WitnessHead.parse(head.document()) == head
    assert head.epoch not in repr(head)
    for changes in ({"extra": True}, {"dispatch_allowed": True}, {"sequence": True},
                    {"status": "pending"}, {"epoch": "BAD"}):
        with pytest.raises((ValueError, KeyError)):
            m.WitnessHead.parse({**head.document(), **changes})
