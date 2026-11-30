"""Independent database, actual restricted logins and product-only restore in CI.

Both databases live on ONE disposable PostgreSQL service for acceptance only.
This proves separate restore scope, not off-device durability or production IAM.
"""

import os
import sys

import pytest

if (
    sys.platform != "linux"
    or os.environ.get("GITHUB_ACTIONS") != "true"
    or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
    or os.environ.get("CIQ_AGENT_CONTROLLER_TEST") != "1"
):
    pytest.skip("Dedicated disposable controller privilege job required", allow_module_level=True)

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from uuid import uuid4

from psycopg import sql
from single_call_fixtures import call_material
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from test_agent_controller_capture import EXPECTED
from test_agent_controller_capture import controller_database as controller_database
from test_agent_controller_capture import engine as engine
from test_agent_controller_capture import scope as scope
from test_agent_controller_capture import setup as setup
from test_agent_single_call_product_linux import installed as installed
from test_agent_single_call_product_linux import ready as ready
from test_agent_single_call_product_linux import recovery_operator as recovery_operator
from test_agent_single_call_product_linux import single_call_material as single_call_material

from ciq_api import agent_single_call_history_store as m
from ciq_api import agent_single_call_recovery as recovery
from ciq_api.agent_single_call_journal import ReportedTokenUsage, SingleCallJournal

PACKAGE = Path(__file__).resolve().parents[3] / "deploy/agent-history/history.sql"
SCHEMA = "ciq_agent_history"


@pytest.fixture
def store(tmp_path, request):
    # Exact opted-in dummy endpoint verified BEFORE connections, DDL or role creation.
    target = (request.getfixturevalue("recovery_operator").target
              if getattr(request, "param", None) == "product" else None)
    admitted = (target.scope.admin.url.render_as_string(hide_password=False)
                if target is not None else EXPECTED)
    assert os.environ.get("TEST_DATABASE_URL") == admitted
    root = create_engine(EXPECTED, isolation_level="AUTOCOMMIT")
    suffix = uuid4().hex[:20]
    database, owner = "ciq_history_"+suffix, "ciq_history_owner_"+suffix
    roles = {name: "ciq_history_"+name+"_"+suffix for name in ("writer", "recovery")}
    passwords = {name: uuid4().hex for name in roles}
    admin, engines = None, {}
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1",
    })
    if target is not None:
        pin = target.pin
    store_id = uuid4()
    try:
        with root.connect() as db:
            assert db.scalar(text("SHOW server_version_num"))[:2] == "17"
            db.execute(text(f'CREATE DATABASE "{database}" TEMPLATE template0'))
        admin = create_engine(root.url.set(database=database))
        with admin.begin() as db:
            raw = db.connection.driver_connection
            raw.execute(sql.SQL("REVOKE ALL ON DATABASE {} FROM PUBLIC").format(
                sql.Identifier(database)))
            raw.execute("REVOKE ALL ON SCHEMA public FROM PUBLIC")
            raw.execute(sql.SQL(PACKAGE.read_text()).format(
                owner=sql.Identifier(owner), history=sql.Identifier(SCHEMA)))
            raw.execute("INSERT INTO ciq_agent_history.installation "
                "SELECT 1,oid,datname,%s,true FROM pg_database WHERE datname=current_database()",
                (store_id,))
            for channel, role in roles.items():
                raw.execute(sql.SQL("CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB "
                    "NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}" ).format(
                    sql.Identifier(role), sql.Literal(passwords[channel])))
                raw.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                    sql.Identifier(database), sql.Identifier(role)))
                raw.execute(sql.SQL("GRANT USAGE ON SCHEMA ciq_agent_history TO {}").format(
                    sql.Identifier(role)))
                signatures = ("append(text,uuid,text,text)",) if channel == "writer" else (
                    "fence(text,uuid)", "latest(text,uuid)")
                for signature in signatures:
                    raw.execute(sql.SQL("GRANT EXECUTE ON FUNCTION ciq_agent_history.{} TO {}")
                        .format(sql.SQL(signature), sql.Identifier(role)))
                raw.execute("INSERT INTO ciq_agent_history.principal "
                    "SELECT %s,oid,rolname,true FROM pg_roles WHERE rolname=%s", (channel, role))
            raw.execute("INSERT INTO ciq_agent_history.attempt(operation_id,pin,enabled) "
                "VALUES(%s,%s,true)", (pin.operation_id, pin.canonical()))
        for channel, role in roles.items():
            engines[channel] = create_engine(
                admin.url.set(username=role, password=passwords[channel]),
                connect_args={"connect_timeout": 3, "options":
                    "-cstatement_timeout=5000 -clock_timeout=2000 "
                    "-cidle_in_transaction_session_timeout=8000"})
        journal = SingleCallJournal.provision(tmp_path / "journal", pin)
        ready_image = journal.path.read_bytes()
        records = [recovery.retain_single_call_history(ready_image, pin)]
        journal.issue(now=datetime.now(UTC))
        issued_image = journal.path.read_bytes()
        records.append(recovery.retain_single_call_history(issued_image, pin))
        journal.observe(b'{"dummy":"private response"}', provider_run_id="private-dummy-id",
                        usage=ReportedTokenUsage(input_tokens=0, output_tokens=0))
        records.append(recovery.retain_single_call_history(journal.path.read_bytes(), pin))
        yield SimpleNamespace(root=root, admin=admin, database=database, owner=owner, roles=roles,
            engines=engines, pin=pin, store_id=store_id, records=records, journal=journal,
            ready_image=ready_image, issued_image=issued_image)
    finally:
        for engine in engines.values():
            engine.dispose()
        if admin is not None:
            with admin.begin() as db:
                raw = db.connection.driver_connection
                raw.execute("DROP SCHEMA IF EXISTS ciq_agent_history CASCADE")
                for role in (*roles.values(), owner):
                    if raw.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone():
                        raw.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
                        raw.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
            admin.dispose()
        with root.connect() as db:
            db.execute(text(f'DROP DATABASE IF EXISTS "{database}" WITH (FORCE)'))
        root.dispose()


def append(s, index, previous=None):
    previous = recovery.digest(s.records[index-1]) if index and previous is None else previous
    return m.append_single_call_history(s.engines["writer"], s.pin, store_id=s.store_id,
        record=s.records[index], previous_sha256=previous)


def fence(s):
    return m.fence_single_call_history(s.engines["recovery"], s.pin, store_id=s.store_id)


def latest(s):
    return m.read_latest_single_call_history(s.engines["recovery"], s.pin, store_id=s.store_id)


def deny(call):
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        call()


def state(s):
    with s.admin.begin() as db:
        return db.execute(text("SELECT fenced,sequence,head_sha256,"
            "(SELECT count(*) FROM ciq_agent_history.record) FROM ciq_agent_history.attempt")).one()


def test_exact_three_phase_history_fence_and_latest_never_allow_dispatch(store):
    s = store
    for index in range(3):
        assert append(s, index) is None
    deny(lambda: latest(s))  # Reading a still-writable head is refused.
    assert fence(s) is None
    head = latest(s)
    assert head.record == s.records[2] and head.sha256 == recovery.digest(s.records[2])
    assert state(s) == (True, 3, head.sha256, 3)
    assert fence(s) is None  # Explicit repeated denial is harmless, never an append retry.
    deny(lambda: append(s, 2))
    assert state(s) == (True, 3, head.sha256, 3)


@pytest.mark.parametrize("count", [0, 1, 2])
def test_early_fence_is_terminal_even_without_a_baseline(store, count):
    s = store
    for index in range(count):
        append(s, index)
    fence(s)
    before = state(s)
    deny(lambda: append(s, count))
    if count:
        head = latest(s)
        assert head.record == s.records[count-1]
    else:
        deny(lambda: latest(s))
    assert state(s) == before and before.fenced is True
    for statement in (
        "UPDATE ciq_agent_history.attempt SET fenced=false",
        "UPDATE ciq_agent_history.attempt SET enabled=false",
        "DELETE FROM ciq_agent_history.attempt",
    ):
        with pytest.raises(DBAPIError), s.admin.begin() as db:
            db.execute(text(statement))
    assert state(s) == before


@pytest.mark.parametrize("bad", ["wrong-predecessor", "replay", "skip", "changed-issued-time"])
def test_stale_replayed_or_skipped_history_cannot_change_head(store, bad):
    s = store
    append(s, 0)
    before = state(s)
    if bad == "wrong-predecessor":
        deny(lambda: append(s, 1, "a"*64))
    elif bad == "replay":
        deny(lambda: append(s, 0))
    elif bad == "skip":
        deny(lambda: append(s, 2, recovery.digest(s.records[0])))
    else:
        append(s, 1)
        before = state(s)
        import json
        record = json.loads(s.records[2])
        record["issued_at"] = s.pin.starts_at.isoformat()
        from ciq_api.agent_contracts import canonical_json
        altered = canonical_json(record).encode()+b"\n"
        deny(lambda: m.append_single_call_history(s.engines["writer"], s.pin,
            store_id=s.store_id, record=altered, previous_sha256=before.head_sha256))
    assert state(s) == before


def test_two_independent_writers_same_predecessor_commit_only_one_head(store):
    s = store
    append(s, 0)
    barrier = Barrier(2)
    def compete(_):
        barrier.wait(timeout=5)
        try:
            append(s, 1)
            return "committed"
        except ValueError:
            return "denied"
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(compete, range(2))) == ["committed", "denied"]
    assert state(s) == (False, 2, recovery.digest(s.records[1]), 2)


@pytest.mark.parametrize("channel,statement", [
    ("writer", "SELECT ciq_agent_history.fence(:pin,:store)"),
    ("writer", "SELECT ciq_agent_history.latest(:pin,:store)"),
    ("recovery", "SELECT ciq_agent_history.append(:pin,:store,NULL,:record)"),
    ("writer", "SELECT * FROM ciq_agent_history.record"),
    ("recovery", "SELECT * FROM ciq_agent_history.attempt"),
    ("writer", "UPDATE ciq_agent_history.attempt SET fenced=false"),
    ("recovery", "TRUNCATE ciq_agent_history.record"),
    ("writer", "SELECT ciq_agent_history._context(:pin,:store,'writer')"),
])
def test_command_separation_and_private_tables(store, channel, statement):
    s = store
    with pytest.raises(DBAPIError), s.engines[channel].begin() as db:
        db.execute(text(statement), {"pin": s.pin.canonical(), "store": s.store_id,
                                    "record": s.records[0].decode()})
    assert state(s) == (False, 0, None, 0)


@pytest.mark.parametrize("fault", [
    "disabled-store", "wrong-database", "wrong-name", "disabled-login",
    "wrong-oid", "inherit", "membership", "disabled-attempt",
])
def test_current_identity_and_scope_loss_refuses_append(store, fault):
    s = store
    with s.admin.begin() as db:
        statements = {
            "disabled-store": "UPDATE ciq_agent_history.installation SET enabled=false",
            "wrong-database": "UPDATE ciq_agent_history.installation SET database_oid=0",
            "wrong-name": "UPDATE ciq_agent_history.installation SET database_name='other'",
            "disabled-login": "UPDATE ciq_agent_history.principal SET enabled=false",
            "wrong-oid": ("UPDATE ciq_agent_history.principal SET login_oid=0 "
                          "WHERE channel='writer'"),
            "inherit": f'ALTER ROLE "{s.roles["writer"]}" INHERIT',
            "membership": f'GRANT "{s.roles["recovery"]}" TO "{s.roles["writer"]}"',
            "disabled-attempt": "UPDATE ciq_agent_history.attempt SET enabled=false",
        }
        db.execute(text(statements[fault]))
    deny(lambda: append(s, 0))
    assert state(s) == (False, 0, None, 0)


@pytest.mark.parametrize("setting", ["SET TRANSACTION ISOLATION LEVEL REPEATABLE READ",
                                    "SET LOCAL synchronous_commit=off"])
def test_stale_snapshot_or_async_commit_is_refused(store, setting):
    s = store
    with pytest.raises(DBAPIError), s.engines["writer"].begin() as db:
        db.execute(text(setting))
        db.execute(text("SELECT ciq_agent_history.append(:pin,:store,NULL,:record)"),
            {"pin": s.pin.canonical(), "store": s.store_id, "record": s.records[0].decode()})
    assert state(s) == (False, 0, None, 0)


def test_immutable_record_and_wrong_independent_store_binding(store):
    s = store
    append(s, 0)
    for statement in ("UPDATE ciq_agent_history.record SET raw='{}'",
                      "DELETE FROM ciq_agent_history.record"):
        with pytest.raises(DBAPIError), s.admin.begin() as db:
            db.execute(text(statement))
    deny(lambda: m.fence_single_call_history(s.engines["recovery"], s.pin, store_id=uuid4()))
    assert state(s) == (False, 1, recovery.digest(s.records[0]), 1)


def test_restore_product_database_from_real_template_does_not_restore_history(store):
    s = store
    product, backup = "ciq_product_"+uuid4().hex[:20], "ciq_backup_"+uuid4().hex[:20]
    product_admin = None
    try:
        with s.root.connect() as db:
            db.execute(text(f'CREATE DATABASE "{product}" TEMPLATE template0'))
        product_admin = create_engine(s.root.url.set(database=product))
        with product_admin.begin() as db:
            db.execute(text("CREATE TABLE local_state(phase text,quarantined boolean)"))
            db.execute(text("INSERT INTO local_state VALUES('ready',false)"))
        product_admin.dispose()  # No live connections while making actual database copy.
        with s.root.connect() as db:
            db.execute(text(f'CREATE DATABASE "{backup}" TEMPLATE "{product}"'))
        for index in range(3):
            append(s, index)
        fence(s)
        independent = state(s)
        with product_admin.begin() as db:
            db.execute(text("UPDATE local_state SET phase='observed',quarantined=true"))
        product_admin.dispose()
        with s.root.connect() as db:
            db.execute(text(f'DROP DATABASE "{product}" WITH (FORCE)'))
            db.execute(text(f'CREATE DATABASE "{product}" TEMPLATE "{backup}"'))
        with product_admin.begin() as db:
            assert db.execute(text("SELECT * FROM local_state")).one() == ("ready", False)
        assert state(s) == independent and independent.fenced is True
        head = latest(s)
        assert head.record == s.records[2]
        # Product /run and ready SQLite also rolled back: still no permission.
        result = recovery.assess_single_call_history(s.ready_image, pin=s.pin,
            retained=head.record, retained_sha256=head.sha256)
        assert result == recovery.RecoveryAssessment("quarantined", s.pin.reserved_units)
        deny(lambda: append(s, 0))
    finally:
        if product_admin is not None:
            product_admin.dispose()
        with s.root.connect() as db:
            for database in (product, backup):
                db.execute(text(f'DROP DATABASE IF EXISTS "{database}" WITH (FORCE)'))


@pytest.mark.parametrize("single_call_material", ["v2"], indirect=True)
@pytest.mark.parametrize("installed", ["fixed-schema"], indirect=True)
@pytest.mark.parametrize("store", ["product"], indirect=True)
@pytest.mark.parametrize("has_baseline", [False, True])
def test_independent_fence_and_product_quarantine_precede_latest_history_capture(
        recovery_operator, store, has_baseline):
    from ciq_api import agent_single_call_history_store as history
    from ciq_api.agent_single_call_recovery import RecoveryAssessment
    op, independent = recovery_operator, store
    s = op.target
    assert independent.pin == s.pin
    assert independent.admin.url.database != s.admin.url.database
    if has_baseline:
        for index, record in enumerate(independent.records):
            history.append_single_call_history(independent.engines["writer"], s.pin,
                store_id=independent.store_id, record=record,
                previous_sha256=(None if index == 0 else
                                 recovery.digest(independent.records[index-1])))
    # Simulate old local ready history; current product SQL is still enabled.
    independent.journal.path.write_bytes(independent.ready_image)
    fd = os.open(independent.journal.directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        def recover():
            return history.assess_independently_quarantined_single_call(
                independent.engines["recovery"], op.runtime, s.pin,
                store_id=independent.store_id, journal_directory_fd=fd,
                journal_owner_uid=os.getuid())
        if has_baseline:
            assert recover() == RecoveryAssessment("quarantined", s.pin.reserved_units)
        else:
            with pytest.raises(ValueError, match="^"+history.ERROR+"$"):
                recover()
    finally:
        os.close(fd)
    with independent.admin.begin() as db:
        assert db.scalar(text("SELECT fenced FROM ciq_agent_history.attempt")) is True
    with s.admin.begin() as db:
        assert db.execute(text("SELECT enabled,quarantined "
            "FROM ciq_agent_single_call.installation")).one() == (False, True)
        assert db.scalar(text("SELECT enabled FROM ciq_agent_single_call.authorization")) is False
    assert independent.journal.path.read_bytes() == independent.ready_image


def test_lost_fence_commit_ack_retains_independent_denial_without_retry(store):
    s = store
    append(s, 0)
    calls = []
    @contextmanager
    def begin():
        with s.engines["recovery"].begin() as connection:
            calls.append("begin")
            yield connection
        calls.append("committed")
        raise OSError("synthetic lost commit ACK")
    uncertain = SimpleNamespace(begin=begin)
    deny(lambda: m.fence_single_call_history(uncertain, s.pin, store_id=s.store_id))
    assert calls == ["begin", "committed"]
    assert state(s) == (True, 1, recovery.digest(s.records[0]), 1)
    deny(lambda: append(s, 1))
    assert latest(s).record == s.records[0]


def test_racing_writer_and_fence_leave_one_stable_terminal_latest_head(store):
    s = store
    append(s, 0)
    barrier = Barrier(2)
    def writer():
        barrier.wait(timeout=5)
        try:
            append(s, 1)
            return "committed"
        except ValueError:
            return "denied"
    def recovery_operator():
        barrier.wait(timeout=5)
        fence(s)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writing, fencing = pool.submit(writer), pool.submit(recovery_operator)
        outcome, _ = writing.result(timeout=10), fencing.result(timeout=10)
    head = latest(s)
    index = 1 if outcome == "committed" else 0
    assert head.record == s.records[index]
    before = state(s)
    assert before == (True, index+1, recovery.digest(s.records[index]), index+1)
    deny(lambda: append(s, index+1))
    assert state(s) == before


@pytest.mark.parametrize("channel,signature,query", [
    ("writer", "fence(text,uuid)", "SELECT ciq_agent_history.fence(:pin,:store)"),
    ("recovery", "append(text,uuid,text,text)",
     "SELECT ciq_agent_history.append(:pin,:store,NULL,:record)"),
])
def test_accidental_cross_channel_execute_grant_does_not_bypass_identity(
        store, channel, signature, query):
    s = store
    with s.admin.begin() as db:
        db.connection.driver_connection.execute(sql.SQL(
            "GRANT EXECUTE ON FUNCTION ciq_agent_history.{} TO {}"
        ).format(sql.SQL(signature), sql.Identifier(s.roles[channel])))
    with pytest.raises(DBAPIError), s.engines[channel].begin() as db:
        db.execute(text(query), {"pin": s.pin.canonical(), "store": s.store_id,
                                 "record": s.records[0].decode()})
    assert state(s) == (False, 0, None, 0)
