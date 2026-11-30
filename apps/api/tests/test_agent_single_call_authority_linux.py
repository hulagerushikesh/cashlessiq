"""Actual restricted off-product authority commands in disposable CI only.

The store shares the disposable PostgreSQL server, NOT physical independence.
The platform callback is synthetic; no production deployment or consent occurs.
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
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from psycopg import sql
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from test_agent_single_call_history_store_linux import append, fence, state
from test_agent_single_call_history_store_linux import store as store

from ciq_api import agent_single_call_authority as m

PACKAGE = Path(__file__).resolve().parents[3] / "deploy/agent-history/authority.sql"


@pytest.fixture
def authority(store):
    s = store
    role, password = "ciq_host_"+uuid4().hex[:20], uuid4().hex
    with s.admin.begin() as db:
        raw = db.connection.driver_connection
        raw.execute(sql.SQL(PACKAGE.read_text()).format(
            owner=sql.Identifier(s.owner), history=sql.Identifier("ciq_agent_history")))
        raw.execute(sql.SQL("CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB "
            "NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}" ).format(
            sql.Identifier(role), sql.Literal(password)))
        raw.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(s.database), sql.Identifier(role)))
        raw.execute(sql.SQL("GRANT USAGE ON SCHEMA ciq_agent_history TO {}").format(
            sql.Identifier(role)))
        raw.execute(sql.SQL("GRANT EXECUTE ON FUNCTION "
            "ciq_agent_history.host(text,uuid,text,text,text) TO {}").format(sql.Identifier(role)))
        raw.execute("INSERT INTO ciq_agent_history.principal "
            "SELECT 'host',oid,rolname,true FROM pg_roles WHERE rolname=%s", (role,))
        raw.execute("INSERT INTO ciq_agent_history.consent(operation_id) VALUES(%s)",
                    (s.pin.operation_id,))
    engine = create_engine(s.admin.url.set(username=role, password=password),
        connect_args={"connect_timeout": 1, "options":
            "-cstatement_timeout=1000 -clock_timeout=1000 "
            "-cidle_in_transaction_session_timeout=2000"})
    s.host_engine, s.host_role = engine, role
    s.platform = Mock(admit=Mock(return_value="fresh"))
    try:
        yield s
    finally:
        engine.dispose()
        with s.admin.begin() as db:
            raw = db.connection.driver_connection
            raw.execute("DELETE FROM ciq_agent_history.principal WHERE channel='host'")
            raw.execute(sql.SQL("DROP OWNED BY {}").format(sql.Identifier(role)))
            raw.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))


def enable(s):
    with s.admin.begin() as db:
        db.execute(text("UPDATE ciq_agent_history.consent SET enabled=true"))


def claim(s):
    return m.ClaimedSingleCallAuthority.claim(
        s.host_engine, s.pin, store_id=s.store_id, platform=s.platform)


def deny(call):
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        call()


def test_manual_consent_default_denial_and_legal_history_progression(authority):
    s = authority
    append(s, 0)
    deny(lambda: claim(s))
    enable(s)
    original = claim(s)
    assert original.admit(s.pin) == "fresh"
    append(s, 1)
    assert original.admit(s.pin) == "fresh"
    append(s, 2)
    assert original.admit(s.pin) == "fresh"
    assert original.close() and state(s).fenced
    assert original.admit(s.pin) == "denied" and not original.close()


@pytest.mark.parametrize("stage", [0, 1, 2])
def test_new_host_claim_fences_original_even_with_valid_old_ready_copy(authority, stage):
    s = authority
    append(s, 0)
    enable(s)
    original = claim(s)
    for index in range(1, stage+1):
        append(s, index)
    # Restored local ready history cannot reconstruct the memory-only capability.
    s.journal.path.write_bytes(s.ready_image)
    deny(lambda: claim(s))
    assert state(s).fenced and original.admit(s.pin) == "denied"
    assert s.journal.path.read_bytes() == s.ready_image
    enable(s)  # Re-enabling consent cannot clear consumed/terminal history.
    deny(lambda: claim(s))
    assert original.close()


def test_same_capability_reclaim_is_recovery_not_idempotent_success(authority):
    s = authority
    append(s, 0)
    enable(s)
    original = claim(s)
    assert original._sample("claim") == "recovery"
    assert state(s).fenced and original.admit(s.pin) == "denied"


def test_parallel_claims_only_one_commits_fresh_then_both_are_fenced(authority):
    s = authority
    append(s, 0)
    enable(s)
    barrier = Barrier(2)
    def contender():
        barrier.wait(timeout=3)
        try:
            return claim(s)
        except ValueError:
            return None
    with ThreadPoolExecutor(max_workers=2) as executor:
        answers = list(executor.map(lambda _: contender(), range(2)))
    owners = [answer for answer in answers if answer is not None]
    assert len(owners) == 1 and state(s).fenced
    assert owners[0].admit(s.pin) == "denied" and owners[0].close()


@pytest.mark.parametrize("source", ["consent", "recovery"])
def test_committed_revocation_fences_original_and_cannot_be_reenabled(authority, source):
    s = authority
    append(s, 0)
    enable(s)
    original = claim(s)
    if source == "consent":
        with s.admin.begin() as db:
            db.execute(text("UPDATE ciq_agent_history.consent SET enabled=false"))
    else:
        fence(s)
    assert original.admit(s.pin) == "denied" and state(s).fenced
    enable(s)
    assert original.admit(s.pin) == "denied"
    deny(lambda: claim(s))
    assert original.close()


@pytest.mark.parametrize("count", [0, 2, 3])
def test_first_claim_requires_independently_retained_ready_head(authority, count):
    s = authority
    for index in range(count):
        append(s, index)
    enable(s)
    deny(lambda: claim(s))
    assert state(s).fenced


@pytest.mark.parametrize("channel", ["writer", "recovery"])
def test_other_channels_denied_even_after_accidental_execute_grant(authority, channel):
    s = authority
    with s.admin.begin() as db:
        db.connection.driver_connection.execute(sql.SQL("GRANT EXECUTE ON FUNCTION "
            "ciq_agent_history.host(text,uuid,text,text,text) TO {}")
            .format(sql.Identifier(s.roles[channel])))
    with pytest.raises(DBAPIError), s.engines[channel].begin() as db:
        db.execute(text("SELECT ciq_agent_history.host(:pin,:store,:cap,:nonce,'claim')"),
            {"pin": s.pin.canonical(), "store": s.store_id, "cap": "a"*64, "nonce": "b"*64})
    assert not state(s).fenced


@pytest.mark.parametrize("statement", [
    "SELECT * FROM ciq_agent_history.host_claim", "SELECT * FROM ciq_agent_history.consent",
    "UPDATE ciq_agent_history.consent SET enabled=true",
    "TRUNCATE ciq_agent_history.host_claim",
    "SELECT ciq_agent_history.fence('{}',NULL)",
])
def test_host_has_no_enrollment_history_or_recovery_access(authority, statement):
    with pytest.raises(DBAPIError), authority.host_engine.begin() as db:
        db.execute(text(statement))


def test_lost_claim_commit_ack_consumes_attempt_without_retry(authority):
    s = authority
    append(s, 0)
    enable(s)
    from contextlib import contextmanager
    original, calls = s.host_engine, []
    @contextmanager
    def begin():
        calls.append("begin")
        with original.begin() as db:
            yield db
        raise OSError("PRIVATE post-COMMIT ACK loss")
    s.host_engine = SimpleNamespace(begin=begin)
    deny(lambda: claim(s))
    assert calls == ["begin"] and not state(s).fenced
    s.host_engine = original
    deny(lambda: claim(s))  # Consumed original, not a ready retry.
    assert state(s).fenced


def test_owner_ordinary_updates_cannot_replace_original_claim(authority):
    s = authority
    append(s, 0)
    enable(s)
    original = claim(s)
    for statement in ("DELETE FROM ciq_agent_history.host_claim",
                      "UPDATE ciq_agent_history.host_claim SET capability_sha256=repeat('a',64)"):
        with pytest.raises(DBAPIError), s.admin.begin() as db:
            db.execute(text(statement))
    assert original.admit(s.pin) == "fresh" and original.close()
