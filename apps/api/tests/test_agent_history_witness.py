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
    engines = {channel: m.WitnessedHistoryEngine(
        SimpleNamespace(begin=begin), s.witness, s.pin, store_id=s.store,
        channel=channel, cursor=cursor) for channel in m.COMMANDS}

    def command(name):
        channel = {"append": "writer", "fence": "recovery"}.get(name, "host")
        params = {**s.params, "action": name} if channel == "host" else s.params
        return engines[channel].command(SHARED[channel], params, lambda answer: answer)

    return SimpleNamespace(command=command, sql=sql_state, cursor=cursor, engines=engines)


SHARED = {"writer": "SELECT ciq_agent_history.append(:pin,:store,:previous,:record)",
          "host": "SELECT ciq_agent_history.host(:pin,:store,:capability,:nonce,:action)",
          "recovery": STATEMENT}


def sql_events(name):
    return ["begin", "checkpoint_open", name, "checkpoint_close", "commit"]


def test_one_reservation_covers_the_attempt_and_every_command_is_confirmed(setup):
    s = setup
    o = shared_cursor_fixture(s)
    for name in ("claim", "check", "append", "check", "append", "check", "retire"):
        assert o.command(name) == "answer"
    assert s.events == [
        "read", "pending", *sql_events("host"), "read",         # claim reserves
        "read", *sql_events("host"), "read",                    # check only confirms
        "read", *sql_events("append"), "pending",               # issue receipt marks
        "read", *sql_events("host"), "read",
        "read", *sql_events("append"), "pending",               # observe receipt marks
        "read", *sql_events("host"), "read",
        "read", *sql_events("host"), "ready"]                   # retirement settles
    head = s.witness.current.head
    assert head.status == "ready" and head.reservation is None
    assert head.sequence == o.sql["sequence"] == 7 and head.epoch == o.sql["epoch"]


def test_same_name_writes_do_not_grow_with_the_number_of_checks(setup):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("claim")
    for _ in range(60):
        o.command("check")
    o.command("append")
    o.command("append")
    o.command("retire")
    # One reservation, one mark per receipt, one settlement: at one write per
    # second this fits the attempt; two per command (126 here) never could.
    assert sum(event in {"pending", "ready"} for event in s.events) == 4
    assert s.witness.current.head.sequence == 64


def test_held_reservation_records_its_receipts_and_keeps_its_owner(setup):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("claim")
    reserved = s.witness.current.head
    assert (reserved.status, reserved.sequence) == ("pending", 0)
    o.command("check")
    assert s.witness.current.head == reserved and o.sql["sequence"] == 2
    o.command("append")
    marked = s.witness.current.head
    assert marked.reservation == reserved.reservation and marked.status == "pending"
    assert (marked.sequence, marked.epoch) == (3, o.sql["epoch"])


def test_settled_owner_reserves_again_with_a_new_reservation(setup):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("fence")
    s.events.clear()
    o.command("fence")
    # The acknowledged ready version is still consumed only by a live CAS.
    assert s.events == ["pending", *sql_events("fence"), "ready"]
    assert s.witness.current.head.sequence == 2


@pytest.mark.parametrize("held", ["pending", "ready"])
@pytest.mark.parametrize("change", ["denied", "metadata-only", "same-head-new-generation"])
def test_shared_cursor_cannot_bypass_concurrent_outside_change(setup, change, held):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("claim" if held == "pending" else "fence")
    if change == "denied":
        m.deny_history_witness(s.witness, pause=Mock())
    elif change == "metadata-only":
        s.witness.current = replace(s.witness.current, metageneration=2)
    else:
        s.witness.current = replace(s.witness.current, generation=99)
    s.events.clear()
    with pytest.raises(ValueError, match=m.ERROR):
        o.command("check")
    # No SQL and no fresh-head fallback.
    only = ["read" if held == "pending" else "pending"]
    assert s.events == only
    for name in ("check", "append", "retire", "fence"):
        with pytest.raises(ValueError, match=m.ERROR):
            o.command(name)
    assert s.events == only


@pytest.mark.parametrize("name", ["claim", "check", "append", "retire", "fence"])
def test_outside_denial_during_sql_withholds_every_committed_result(setup, name):
    s = setup
    o = shared_cursor_fixture(s)
    if name != "claim":
        o.command("claim")
    channel = {"append": "writer", "fence": "recovery"}.get(name, "host")

    def deny(answer):
        m.deny_history_witness(s.witness, pause=Mock())
        return answer

    params = {**s.params, "action": name} if channel == "host" else s.params
    with pytest.raises(ValueError, match=m.ERROR):
        o.engines[channel].command(SHARED[channel], params, deny)
    assert s.events[-2] == "commit" and s.witness.current.head.status == "denied"
    before = list(s.events)
    with pytest.raises(ValueError, match=m.ERROR):
        o.command("check")
    assert s.events == before


@pytest.mark.parametrize("name", ["check", "append", "retire", "fence"])
def test_held_reservation_still_fences_independent_sql_rollback(setup, name):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("claim")
    restored = dict(o.sql)
    o.command("check")
    o.sql.update(restored)  # Outside is unchanged; this owner's own position is not.
    s.events.clear()
    with pytest.raises(ValueError, match=m.ERROR):
        o.command(name)
    assert s.events == ["read", "begin", "checkpoint_open"]
    assert s.witness.current.head.status == "pending"


def test_settled_cursor_still_fences_independent_sql_rollback(setup):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("fence")
    o.sql.update(sequence=0, epoch=s.head.epoch, state_sha256=s.head.state_sha256)
    s.events.clear()
    with pytest.raises(ValueError, match=m.ERROR):
        o.command("fence")
    assert s.events == ["pending", "begin", "checkpoint_open"]
    assert s.witness.current.head.status == "pending"


@pytest.mark.parametrize("name,fault,status", [
    ("check", "confirm", "pending"), ("append", "before-pending", "pending"),
    ("append", "after-pending", "pending"), ("retire", "before-ready", "pending"),
    ("retire", "after-ready", "ready"),
])
def test_shared_cursor_lost_outside_ack_fences_all_channels(setup, name, fault, status):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("claim")
    s.witness.fault = fault
    with pytest.raises(ValueError, match=m.ERROR):
        o.command(name)
    assert s.witness.current.head.status == status
    s.witness.fault = None
    before = list(s.events)
    for later in ("check", "append", "retire", "fence"):
        with pytest.raises(ValueError, match=m.ERROR):
            o.command(later)
    assert s.events == before


def test_abandoned_reservation_is_terminal_for_every_new_owner(setup):
    s = setup
    o = shared_cursor_fixture(s)
    o.command("claim")
    o.command("check")
    s.events.clear()
    for cursor in (None, m.OriginalWitnessCursor(s.witness, s.pin, store_id=s.store)):
        other = m.WitnessedHistoryEngine(s.raw, s.witness, s.pin, store_id=s.store,
                                         channel="recovery", cursor=cursor)
        with pytest.raises(ValueError, match=m.ERROR):
            other.command(STATEMENT, s.params, lambda answer: answer)
    assert s.events == ["read", "read"]


@pytest.mark.parametrize("action", [None, "", "CHECK", "admit", ["check"]])
def test_unknown_host_action_precedes_every_outside_access(setup, action):
    s = setup
    host = shared_cursor_fixture(s).engines["host"]
    with pytest.raises(ValueError, match=m.ERROR):
        host.command(SHARED["host"], {**s.params, "action": action}, lambda answer: answer)
    assert s.events == []


@pytest.mark.parametrize("change", ["behind", "same-sequence", "scope", "ready-ahead", "denied"])
def test_cursor_refuses_an_impossible_position(setup, change):
    s = setup
    cursor = m.OriginalWitnessCursor(s.witness, s.pin, store_id=s.store)
    held = replace(s.head, status="pending", reservation="d"*64, sequence=3)
    ahead = replace(held, sequence=4, epoch="e"*64)
    outside, inside = {
        "behind": (held, replace(ahead, sequence=2)),
        "same-sequence": (held, replace(ahead, sequence=3)),
        "scope": (held, replace(ahead, store_id=uuid4())),
        "ready-ahead": (s.head, replace(s.head, sequence=1, epoch="e"*64)),
        "denied": (replace(s.head, status="denied"),)*2,
    }[change]
    cursor.begin()
    with pytest.raises(ValueError):
        cursor.finish(m.VersionedWitnessHead(5, outside), inside)


def test_operator_denial_waits_between_its_read_and_its_only_write(setup):
    s = setup
    pause = Mock(side_effect=lambda seconds: s.events.append(seconds))
    m.deny_history_witness(s.witness, pause=pause)
    assert s.events == ["read", m.WRITE_SPACING_SECONDS, "denied"]
    assert m.WRITE_SPACING_SECONDS > 1


def test_write_racing_the_denial_pause_requires_quarantine_not_a_retry(setup):
    s = setup
    def race(_):
        s.witness.current = replace(s.witness.current, generation=9)
    with pytest.raises(OSError):
        m.deny_history_witness(s.witness, pause=race)
    assert s.events == ["read", "denied"] and s.witness.current.head.status == "ready"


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
    m.deny_history_witness(s.witness, pause=Mock())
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
