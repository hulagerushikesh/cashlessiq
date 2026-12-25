"""Actual SQL and same-database restore against an independently retained stub.

Disposable opted-in CI only. The conditional object is in memory outside the
dump; this proves protocol/restore behavior, NOT production GCS/IAM or durability.
"""

import os
import sys

import pytest

if (sys.platform != "linux" or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
        or os.environ.get("CIQ_AGENT_CONTROLLER_TEST") != "1"):
    pytest.skip("Disposable restricted-history witness job required", allow_module_level=True)

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

from history_witness_fixture import ConditionalWitness
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_agent_ledger_recovery import recovery_service as recovery_service
from test_agent_ledger_recovery import service_command
from test_agent_single_call_authority_linux import authority as authority
from test_agent_single_call_history_store_linux import store as store

from ciq_api import agent_history_witness as m
from ciq_api import agent_single_call_history_store as history
from ciq_api.agent_single_call_authority import ClaimedSingleCallAuthority

PACKAGE = Path(__file__).resolve().parents[3] / "deploy/agent-history/witness.sql"


@pytest.fixture
def witnessed(authority):
    s = authority
    # Exclusive operator enrollment. No runtime may initialize/reseed a witness.
    with s.admin.begin() as db:
        raw = db.connection.driver_connection
        raw.execute("UPDATE ciq_agent_history.consent SET enabled=true")
        raw.execute(sql.SQL(PACKAGE.read_text()).format(
            owner=sql.Identifier(s.owner), history=sql.Identifier("ciq_agent_history")))
        raw.execute("INSERT INTO ciq_agent_history.checkpoint(operation_id,epoch) VALUES(%s,%s)",
                    (s.pin.operation_id, "a"*64))
        for role in (*s.roles.values(), s.host_role):
            for signature in ("checkpoint_open(text,uuid,text,bigint,text)",
                              "checkpoint_close(text,uuid,text,bigint,text,text)"):
                raw.execute(sql.SQL("GRANT EXECUTE ON FUNCTION ciq_agent_history.{} TO {}")
                            .format(sql.SQL(signature), sql.Identifier(role)))
        snapshot = db.scalar(text("SELECT ciq_agent_history._checkpoint_state(:pin,:store)"),
                             {"pin": s.pin.canonical(), "store": s.store_id})
    head = m.WitnessHead(s.store_id, snapshot["pin_sha256"], 0, "a"*64, snapshot["state_sha256"])
    s.witness = ConditionalWitness(head)
    s.raw_engines = {**s.engines, "host": s.host_engine}
    s.wrapped = {channel: m.WitnessedHistoryEngine(engine, s.witness, s.pin,
                    store_id=s.store_id, channel=channel)
                 for channel, engine in s.raw_engines.items()}
    yield s


def append(s, phase):
    from ciq_api.agent_single_call_recovery import digest
    history.append_single_call_history(s.wrapped["writer"], s.pin, store_id=s.store_id,
        record=s.records[phase], previous_sha256=digest(s.records[phase-1]) if phase else None)


def claim(s):
    return ClaimedSingleCallAuthority.claim(s.wrapped["host"], s.pin,
                                            store_id=s.store_id, platform=s.platform)


def test_full_history_claim_check_retirement_and_recovery_share_one_external_cursor(witnessed):
    s = witnessed
    append(s, 0)
    original = claim(s)
    assert original.admit(s.pin) == "fresh"
    append(s, 1)
    append(s, 2)
    assert original.admit(s.pin) == "fresh" and original.close()
    history.fence_single_call_history(s.wrapped["recovery"], s.pin, store_id=s.store_id)
    head = history.read_latest_single_call_history(
        s.wrapped["recovery"], s.pin, store_id=s.store_id)
    assert head.record == s.records[2] and s.witness.current.head.sequence == 9
    assert s.witness.current.head.status == "ready"
    with s.admin.begin() as db:
        row = db.execute(text(
            "SELECT sequence,opened_xid,used FROM ciq_agent_history.checkpoint")).one()
        assert row == (9, None, False)


def share_cursor(s):
    """Use one coordinator's cursor for later commands, as the protected session does."""
    cursor = m.OriginalWitnessCursor(s.witness, s.pin, store_id=s.store_id)
    s.wrapped = {channel: m.WitnessedHistoryEngine(engine, s.witness, s.pin,
                    store_id=s.store_id, channel=channel, cursor=cursor)
                 for channel, engine in s.raw_engines.items()}
    s.witness.events.clear()


def test_one_reservation_covers_an_attempt_without_rewriting_the_outside_record(witnessed):
    s = witnessed
    append(s, 0)
    share_cursor(s)
    original = claim(s)
    for _ in range(12):
        assert original.admit(s.pin) == "fresh"
    append(s, 1)
    assert original.admit(s.pin) == "fresh"
    append(s, 2)
    assert original.admit(s.pin) == "fresh" and original.close()
    writes = [event for event in s.witness.events if event != "read"]
    assert writes == ["pending", "pending", "pending", "ready"]  # Reserve, two marks, settle.
    with s.admin.begin() as db:
        row = db.execute(text(
            "SELECT sequence,epoch,opened_xid,used FROM ciq_agent_history.checkpoint")).one()
        assert row == (19, s.witness.current.head.epoch, None, False)
    assert s.witness.current.head.sequence == 19 and s.witness.current.head.status == "ready"


def test_witnessed_local_proof_holds_current_sql_consent_until_commit(witnessed):
    s = witnessed
    append(s, 0)
    original = claim(s)
    before = s.witness.current.head.sequence

    def proof():
        assert s.witness.current.head.status == "pending"
        # A separate privileged transaction cannot change consent during the
        # guarded local proof. The fixture never commits that attempted edit.
        with pytest.raises(DBAPIError) as error, s.admin.begin() as db:
            db.execute(text("SET LOCAL lock_timeout='100ms'"))
            db.execute(text("UPDATE ciq_agent_history.consent SET enabled=false"))
        assert error.value.orig.sqlstate == "55P03"

    assert original.admit_bracketed(s.pin, proof) == "fresh"
    assert s.witness.current.head.sequence == before + 1
    assert s.witness.current.head.status == "ready"
    assert original.close()


@pytest.mark.parametrize("command", ["append", "host", "fence", "latest", "private"])
def test_sql_commands_cannot_bypass_checkpoint_on_witness_installation(witnessed, command):
    s = witnessed
    channel = "writer" if command == "append" else "host" if command == "host" else "recovery"
    statements = {
        "append": "SELECT ciq_agent_history.append(:pin,:store,NULL,:record)",
        "host": "SELECT ciq_agent_history.host(:pin,:store,:epoch,:epoch,'claim')",
        "fence": "SELECT ciq_agent_history.fence(:pin,:store)",
        "latest": "SELECT ciq_agent_history.latest(:pin,:store)",
        "private": "SELECT ciq_agent_history._unwitnessed_context(:pin,:store,'recovery')",
    }
    with pytest.raises(DBAPIError), s.raw_engines[channel].begin() as db:
        db.scalar(text(statements[command]), {"pin": s.pin.canonical(), "store": s.store_id,
                                              "record": s.records[0].decode(), "epoch": "a"*64})
    assert s.witness.events == []


def test_open_cannot_close_without_exactly_one_command(witnessed):
    s = witnessed
    params = {"pin": s.pin.canonical(), "store": s.store_id, "epoch": "a"*64, "next": "b"*64}
    with pytest.raises(DBAPIError), s.raw_engines["recovery"].begin() as db:
        db.scalar(text("SELECT ciq_agent_history.checkpoint_open(:pin,:store,'recovery',0,:epoch)"),
                  params)
        db.scalar(text("SELECT ciq_agent_history.checkpoint_close("
                       ":pin,:store,'recovery',0,:epoch,:next)"), params)


def test_second_command_same_sql_transaction_is_refused(witnessed):
    s = witnessed
    params = {"pin": s.pin.canonical(), "store": s.store_id, "epoch": "a"*64}
    with pytest.raises(DBAPIError), s.raw_engines["recovery"].begin() as db:
        db.scalar(text("SELECT ciq_agent_history.checkpoint_open(:pin,:store,'recovery',0,:epoch)"),
                  params)
        for _ in range(2):
            db.scalar(text("SELECT ciq_agent_history.fence(:pin,:store)"), params)


@pytest.mark.parametrize("mutation", [
    "UPDATE ciq_agent_history.consent SET enabled=false",
    "UPDATE ciq_agent_history.principal SET enabled=false WHERE channel='writer'",
    "UPDATE ciq_agent_history.checkpoint SET epoch=repeat('b',64)",
])
def test_uncheckpointed_state_change_denies_before_host_claim(witnessed, mutation):
    s = witnessed
    append(s, 0)
    with s.admin.begin() as db:
        db.execute(text(mutation))
    with pytest.raises(ValueError):
        claim(s)
    assert s.witness.current.head.status == "pending"
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 0


@pytest.mark.parametrize("fault", ["sql-commit", "before-ready", "after-ready"])
def test_actual_committed_claim_with_lost_ack_never_becomes_second_claim(witnessed, fault):
    s = witnessed
    append(s, 0)
    if fault == "sql-commit":
        raw = s.raw_engines["host"]
        @contextmanager
        def begin():
            with raw.begin() as db:
                yield db
            raise OSError("PRIVATE lost SQL commit ACK")
        s.wrapped["host"]._engine = SimpleNamespace(begin=begin)
    else:
        s.witness.fault = fault
    with pytest.raises(ValueError):
        claim(s)
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 1
    other = m.WitnessedHistoryEngine(s.raw_engines["host"], s.witness, s.pin,
                                     store_id=s.store_id, channel="host")
    with pytest.raises(ValueError):
        ClaimedSingleCallAuthority.claim(other, s.pin, store_id=s.store_id, platform=s.platform)
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 1


def test_two_command_cas_conflict_never_allows_both_claims(witnessed):
    s = witnessed
    append(s, 0)
    barrier = Barrier(2)
    old_read = s.witness.read
    def read():
        value = old_read()
        barrier.wait(timeout=3)
        return value
    s.witness.read = read
    def contender(_):
        engine = m.WitnessedHistoryEngine(s.raw_engines["host"], s.witness, s.pin,
                                          store_id=s.store_id, channel="host")
        try:
            return ClaimedSingleCallAuthority.claim(engine, s.pin,
                store_id=s.store_id, platform=Mock(admit=Mock(return_value="fresh")))
        except ValueError:
            return None
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(contender, range(2)))
    assert sum(value is not None for value in results) == 1
    s.witness.read = old_read
    for value in results:
        if value is not None:
            assert value.close()


def test_outside_denial_during_committed_claim_prevents_completion_ack(witnessed):
    s = witnessed
    append(s, 0)
    original_replace = s.witness.replace
    def replace(before, head):
        if head.status == "ready":
            m.deny_history_witness(s.witness, pause=Mock())
        return original_replace(before, head)
    s.witness.replace = replace
    with pytest.raises(ValueError):
        claim(s)
    assert s.witness.current.head.status == "denied"
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 1


@pytest.mark.parametrize("table", ["host_claim", "record"])
def test_state_digest_detects_partial_restore_even_when_new_cursor_is_preserved(witnessed, table):
    s = witnessed
    append(s, 0)
    original = claim(s)
    append(s, 1)
    checkpoint = s.witness.current.head
    with s.admin.begin() as db:
        if table == "host_claim":
            db.execute(text("TRUNCATE ciq_agent_history.host_claim"))
        else:
            db.execute(text("ALTER TABLE ciq_agent_history.record DISABLE TRIGGER record_guard"))
            db.execute(text("DELETE FROM ciq_agent_history.record WHERE sequence=2"))
            db.execute(text("ALTER TABLE ciq_agent_history.record ENABLE TRIGGER record_guard"))
        row = db.execute(text("SELECT sequence,epoch FROM ciq_agent_history.checkpoint")).one()
        assert row == (checkpoint.sequence, checkpoint.epoch)
    assert original.admit(s.pin) == "denied" and s.witness.current.head.status == "pending"


def test_restore_during_a_held_reservation_is_refused_by_memory_and_by_the_record(
        witnessed, recovery_service):
    import subprocess
    s = witnessed
    append(s, 0)
    share_cursor(s)
    original = claim(s)
    dump = service_command(recovery_service, "pg_dump", "-U", "postgres", "-d", s.database,
        "--format=custom", "--schema=ciq_agent_history", "--lock-wait-timeout=2s",
        stdout=subprocess.PIPE).stdout
    assert original.admit(s.pin) == "fresh"  # Advances SQL but writes nothing outside.
    before = s.witness.current
    assert before.head.status == "pending" and before.head.sequence == 1
    for engine in (s.admin, *s.raw_engines.values()):
        engine.dispose()
    service_command(recovery_service, "pg_restore", "-U", "postgres", "-d", s.database,
        "--clean", "--if-exists", "--exit-on-error", "--single-transaction", input=dump,
        stdout=subprocess.PIPE)
    # The original process holds the newer position; the record alone does not.
    assert original.admit(s.pin) == "denied" and s.witness.current == before
    # A replacement process has no such memory. The unfinished reservation
    # stays pending outside, so it is refused before any SQL command.
    share_cursor(s)
    with pytest.raises(ValueError):
        claim(s)
    assert s.witness.events == ["read"] and s.witness.current == before


@pytest.mark.parametrize("phase", ["ready", "claimed", "issued", "observed", "retired", "denied"])
def test_real_same_database_restore_cannot_erase_outside_progress(
        witnessed, recovery_service, phase):
    s = witnessed
    append(s, 0)
    original = claim(s) if phase == "claimed" else None
    # Real schema/rows/functions/ACL dump, keeping the database/login OIDs intact.
    import subprocess
    dump = service_command(recovery_service, "pg_dump", "-U", "postgres", "-d", s.database,
        "--format=custom", "--schema=ciq_agent_history", "--lock-wait-timeout=2s",
        stdout=subprocess.PIPE).stdout
    assert 0 < len(dump) < 1_000_000
    if original is None:
        original = claim(s)  # Every case advances beyond the retained SQL backup.
    else:
        assert original.admit(s.pin) == "fresh"  # Cursor advances even for a no-op check.
    if phase in {"issued", "observed", "retired"}:
        append(s, 1)
    if phase in {"observed", "retired"}:
        append(s, 2)
    if phase == "retired":
        assert original.close()
    if phase == "denied":
        m.deny_history_witness(s.witness, pause=Mock())  # BEFORE administrative revocation/restore.
    before = s.witness.current
    for engine in (s.admin, *s.raw_engines.values()):
        engine.dispose()
    service_command(recovery_service, "pg_restore", "-U", "postgres", "-d", s.database,
        "--clean", "--if-exists", "--exit-on-error", "--single-transaction", input=dump,
        stdout=subprocess.PIPE)
    assert s.witness.current == before
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == int(
            phase == "claimed")
        assert db.scalar(text("SELECT sequence FROM ciq_agent_history.attempt")) == 1
        assert db.scalar(text("SELECT enabled FROM ciq_agent_history.consent")) is True
    # Both the old memory capability and a new host are refused. The restored
    # ready/consent/empty claim cannot reach private inputs or provider dispatch.
    assert original.admit(s.pin) == "denied"
    other = m.WitnessedHistoryEngine(s.raw_engines["host"], s.witness, s.pin,
                                     store_id=s.store_id, channel="host")
    with pytest.raises(ValueError):
        ClaimedSingleCallAuthority.claim(other, s.pin, store_id=s.store_id, platform=s.platform)
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == int(
            phase == "claimed")
