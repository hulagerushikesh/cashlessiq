"""Enroll after retired attempts, on a disposable PostgreSQL only.

Nothing deletes a retired attempt, so every later session starts with all of them.
On 24 December 2026 a live audit stopped because the statements described one of the
two retained attempts. These rounds run every generated statement against a database
that keeps up to three earlier attempts, and require each wrong account to be refused.
"""

import json
import secrets
import shutil
from collections.abc import Callable
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from time import time
from typing import NamedTuple
from uuid import uuid4

from ciq_api.agent_single_call_journal import ReviewedCallPin, SingleCallJournal
from ciq_api.agent_single_call_recovery import retain_single_call_history

from scripts import agent_gcp_full_history as statements


class Database(NamedTuple):
    # Runs one script as the fixture's superuser; raises RuntimeError on refusal.
    sql: Callable[[str], str]
    # Answers whether the catalog audit accepts this account of the retained attempts.
    audit: Callable[[list | None], bool]
    store: str
    name: str
    listen_addresses: str


def refused(action, label):
    try:
        action()
    except RuntimeError:
        return
    raise AssertionError(label)


def synthetic_pin():
    now = datetime.now(UTC)
    return ReviewedCallPin(
        grant_id=uuid4(), database_id=uuid4(), epoch_id=uuid4(), operation_id=uuid4(),
        submission_id=uuid4(), approval_sha256="a" * 64, binding_sha256="b" * 64,
        request_sha256="c" * 64, config_sha256="d" * 64, source_sha256="e" * 64,
        provider_identity_sha256="f" * 64, hostname="reviewed-account.snowflakecomputing.com",
        starts_at=now, ends_at=now + timedelta(hours=1), reserved_units=20,
        provider_seconds=8, max_tokens=256,
    )


def wrong_accounts(retained):
    """Every way to misdescribe what the database still holds."""
    if not retained:
        return {}
    cursor, claims = deepcopy(retained), deepcopy(retained)
    cursor[0]["checkpoint"]["epoch"] = secrets.token_hex(32)
    claims[0]["claims"] = 1 - claims[0]["claims"]
    wrong = {"no retained attempt": None, "changed retired cursor": cursor,
             "changed claim count": claims}
    if len(retained) > 1:
        wrong |= {"only the newest": retained[-1:], "only the oldest": retained[:-1]}
    if len(retained) > 2:
        wrong["a middle attempt left out"] = [retained[0], *retained[2:]]
    return wrong


def enroll_after(database, pin, retained, directory, *, claimed=False, stopped_at=9):
    """Run one attempt to its retired end and return its captured evidence."""
    assert type(stopped_at) is int and stopped_at > 0
    sql, store, previous = database.sql, database.store, list(retained) or None
    wrong = wrong_accounts(retained)
    journal = SingleCallJournal.provision(directory, pin)
    record = retain_single_call_history(journal.path.read_bytes(), pin).decode()
    epoch = secrets.token_hex(32)

    def seed(account):
        return json.loads(sql(statements.seed_sql(pin, record, store, epoch, previous=account)))

    def arm(account):
        passwords = {role: secrets.token_hex(32) for role in statements.ROLES}
        query = statements.arm_sql(pin, passwords, int(time()) + 112,
                                   recovery=False, previous=account)
        assert query.count("<> '10.42.0.3'") == 1
        # Only the address differs: this fixture never listens on the private network.
        sql(query.replace("<> '10.42.0.3'", f"<> '{database.listen_addresses}'"))

    def deny(account):
        return sql(statements.deny_consent_sql(pin, previous=account))

    def retire(account):
        return sql(statements.retire_sql(previous=account))

    identity = json.loads(sql(
        "SELECT jsonb_build_object('oid',(SELECT oid::bigint FROM pg_database"
        " WHERE datname=current_database()),'system',"
        "(SELECT system_identifier::text FROM pg_control_system()));"))

    def capture(account):
        query = statements.retired_evidence_sql(
            pin, store, identity["oid"], identity["system"], previous=account)
        return json.loads(sql(query.replace(
            "current_setting('listen_addresses')<>''",
            f"current_setting('listen_addresses')<>'{database.listen_addresses}'",
        ).replace("'ciq_history'", f"'{database.name}'")))

    proof = f"SELECT {statements.retained_attempts(previous, store).proof};"
    assert database.audit(previous)
    for label, account in wrong.items():
        assert not database.audit(account), label
        refused(lambda value=account: seed(value), label + " accepted for enrollment")
    initial = seed(previous)
    assert initial["sequence"] == 0 and initial["epoch"] == epoch
    current = json.loads(sql(statements.readback_sql(pin, store)))
    assert current["records"] == 1 and current["claims"] == 0 and current["consent"] is True
    assert current["record"] == record
    assert sql(proof) == "t"
    for label, account in wrong.items():
        refused(lambda value=account: arm(value), label + " accepted for admission")
    arm(previous)
    assert sql(statements.disarm_sql()) == "t"
    if claimed:
        # The live attempts stopped after their claim, with the cursor already moved on.
        operation = str(pin.operation_id)
        sql(f"""BEGIN;
INSERT INTO {statements.SCHEMA}.host_claim(operation_id,capability_sha256)
 VALUES ('{operation}','{secrets.token_hex(32)}');
UPDATE {statements.SCHEMA}.checkpoint SET sequence={stopped_at} WHERE operation_id='{operation}';
COMMIT;""")
    assert deny(previous) == "t"
    assert retire(previous) == "t"
    # Both statements only repeat their own idempotent stop before they answer.
    for label, account in wrong.items():
        assert deny(account) == "f" and retire(account) == "f", label
        refused(lambda value=account: capture(value), label + " accepted as evidence")
    captured = capture(previous)
    assert captured["attempt"]["pin"] == pin.canonical()
    assert captured["attempt"]["fenced"] and not captured["consent"]
    assert [item["raw"] for item in captured["records"]] == [record]
    assert captured["claims"] == int(claimed)
    assert captured["checkpoint"]["sequence"] == (stopped_at if claimed else 0)
    assert sql(proof) == "t"
    shutil.rmtree(journal.directory)
    return captured
