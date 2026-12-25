"""Statements for a history database that already keeps retired attempts.

Text only. `scripts/test_agent_gcp_full_bundle.py` runs the same statements on a
disposable PostgreSQL with one and then two retained attempts.
"""

import copy
import hashlib
import importlib.util
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from ciq_api import agent_single_call_journal as journal
from ciq_api.agent_single_call_recovery import retain_single_call_history

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location(
    "agent_gcp_full_history", ROOT / "scripts/agent_gcp_full_history.py")
statements = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(statements)

NOW = datetime.now(UTC)
STORE = str(uuid4())
PASSWORDS = {role: "a" * 64 for role in statements.ROLES}


def ready(directory):
    pin = journal.ReviewedCallPin(
        grant_id=uuid4(), database_id=uuid4(), epoch_id=uuid4(), operation_id=uuid4(),
        submission_id=uuid4(), approval_sha256="a" * 64, binding_sha256="b" * 64,
        request_sha256="c" * 64, config_sha256="d" * 64, source_sha256="e" * 64,
        provider_identity_sha256="f" * 64, hostname="reviewed-account.snowflakecomputing.com",
        starts_at=NOW, ends_at=NOW + timedelta(hours=1), reserved_units=20,
        provider_seconds=8, max_tokens=256,
    )
    call = journal.SingleCallJournal.provision(directory, pin)
    return pin, retain_single_call_history(call.path.read_bytes(), pin).decode()


def retired(directory, claims):
    pin, raw = ready(directory)
    operation, sha = str(pin.operation_id), hashlib.sha256(raw.encode()).hexdigest()
    return {
        "installation": {"store_id": STORE, "enabled": False},
        "attempt": {"pin": pin.canonical(), "operation_id": operation, "enabled": True,
                    "fenced": True, "sequence": 1, "head_sha256": sha},
        "records": [{"operation_id": operation, "sequence": 1, "raw": raw, "sha256": sha}],
        "consent": False, "claims": claims,
        "checkpoint": {"sequence": 9, "epoch": "b" * 64, "transaction_open": False,
                       "used": False},
    }


@pytest.fixture
def older(tmp_path):
    return retired(tmp_path / "older", claims=1)


@pytest.fixture
def newer(tmp_path):
    return retired(tmp_path / "newer", claims=0)


@pytest.fixture
def fresh(tmp_path):
    return ready(tmp_path / "fresh")


def rendered(fresh, previous):
    pin, record = fresh
    expiry = int(NOW.timestamp()) + 100
    return {
        "seed": statements.seed_sql(pin, record, STORE, "c" * 64, previous=previous),
        "arm": statements.arm_sql(pin, PASSWORDS, expiry, recovery=False, previous=previous),
        "arm-recovery": statements.arm_sql(pin, PASSWORDS, expiry, recovery=True,
                                           previous=previous),
        "evidence": statements.retired_evidence_sql(pin, STORE, 16384, "7", previous=previous),
        "deny": statements.deny_consent_sql(pin, previous=previous),
        "retire": statements.retire_sql(previous=previous),
    }


def test_every_retained_attempt_is_proved_and_counted(older, newer, fresh):
    both = [older, newer]
    kept = statements.retained_attempts(both, STORE)
    assert (kept.attempts, kept.records, kept.claims) == (2, 2, 1)
    proofs = [statements.retired_guard(item, STORE)[1] for item in both]
    texts = rendered(fresh, both)
    for name, text in texts.items():
        assert all(text.count(proof) == 1 for proof in proofs), name
    schema = statements.SCHEMA
    # Before enrollment two attempts are kept; afterwards the new one makes three.
    for table, total in (("attempt", 2), ("record", 2), ("consent", 2), ("host_claim", 1),
                         ("checkpoint", 2)):
        assert f"(SELECT count(*)={total} FROM {schema}.{table})" in texts["seed"]
    for name, records, claims in (("arm", 3, 1), ("arm-recovery", 5, 2)):
        for table, total in (("attempt", 3), ("consent", 3), ("record", records),
                             ("host_claim", claims)):
            assert f"(SELECT count(*) FROM {schema}.{table})<>{total}\n" in texts[name]
    for table in ("attempt", "consent", "checkpoint"):
        assert f"(SELECT count(*) FROM {schema}.{table})<>3\n" in texts["evidence"]
    assert f"count(*)+2 FROM {schema}.record" in texts["evidence"]
    assert f"count(*)+1 FROM {schema}.host_claim" in texts["evidence"]
    for table in ("attempt", "consent"):
        assert f"(SELECT count(*)=3 FROM {schema}.{table})" in texts["deny"]
    assert f"(SELECT count(*)<=3 FROM {schema}.attempt)" in texts["retire"]


def test_one_history_reads_the_same_alone_or_as_a_list(older, fresh):
    assert rendered(fresh, older) == rendered(fresh, [older])
    assert statements.retained_attempts(None) == (0, 0, 0, "true")


def test_incomplete_or_mixed_histories_are_refused(older, newer, fresh):
    elsewhere = copy.deepcopy(newer)
    elsewhere["installation"]["store_id"] = str(uuid4())
    enabled = copy.deepcopy(newer)
    enabled["consent"] = True
    for wrong in ([], (older, newer), [older, older], [older, elsewhere], [older, enabled]):
        for store in (None, STORE):
            with pytest.raises(ValueError, match=statements.ERROR):
                statements.retained_attempts(wrong, store)
    pin, _ = fresh
    kept = statements.retained_attempts([older, newer], STORE, str(pin.operation_id))
    assert kept.attempts == 2
    for item in (older, newer):
        with pytest.raises(ValueError, match=statements.ERROR):
            statements.retained_attempts([older, newer], STORE, item["attempt"]["operation_id"])


def test_catalog_audit_covers_every_retained_attempt(older, newer):
    # The aligned audit must still contain the exact block that is replaced.
    source = (ROOT / "scripts/prepare_agent_history_alignment.py").read_text()
    assert source.replace("{namespace}", statements.SCHEMA).count(statements.EMPTY_HISTORY) == 1
    audit = "IF false\n    " + statements.EMPTY_HISTORY + "\n THEN"
    text = statements.retired_audit_sql(audit, [older, newer], STORE)
    for item in (older, newer):
        assert text.count(statements.retired_guard(item, STORE)[1]) == 1
    for table, total in (("attempt", 2), ("record", 2), ("consent", 2), ("host_claim", 1),
                         ("checkpoint", 2)):
        assert f"OR (SELECT count(*) FROM {statements.SCHEMA}.{table})<>{total}" in text
    assert "EXISTS" not in text
    for wrong, previous in (("IF false THEN", [older]), (audit * 2, [older]), (audit, None)):
        with pytest.raises(ValueError, match=statements.ERROR):
            statements.retired_audit_sql(wrong, previous, STORE)


def probe_expiries(skewed):
    now = int(NOW.timestamp())
    return ({"writer": now + 200, "recovery": now - 60, "host": now + 43} if skewed
            else dict.fromkeys(statements.ROLES, now + 112))


@pytest.mark.parametrize("skewed", (False, True))
def test_failure_probe_arming_enrolls_nothing_and_counts_every_attempt(older, newer, skewed):
    both, schema = [older, newer], statements.SCHEMA
    text = statements.arm_refusal_probe_sql(
        PASSWORDS, probe_expiries(skewed), skewed=skewed, previous=both)
    assert "INSERT" not in text and text.count("BEGIN;") == text.count("COMMIT;") == 1
    assert f"UPDATE {schema}.attempt" not in text and f"UPDATE {schema}.consent" not in text
    assert text.index("END $guard$;") < text.index("UPDATE ") < text.index("ALTER ROLE ")
    assert "<> '10.42.0.3'" in text and f"NOT {statements.DISARMED}" in text
    for item in both:
        assert text.count(statements.retired_guard(item, STORE)[1]) == 1
    for table, total in (("attempt", 2), ("record", 2), ("consent", 2), ("host_claim", 1),
                         ("checkpoint", 2)):
        assert f"(SELECT count(*) FROM {schema}.{table})<>{total}\n" in text
    windows = ((150, 240), (-600, -5), (20, 44)) if skewed else ((45, 120),) * 3
    for low, high in windows:
        assert f"BETWEEN interval '{low} seconds' AND interval '{high} seconds'" in text
    assert text.count("ALTER ROLE ciq_history_") == 3


def test_failure_probe_arming_refuses_unreviewed_input(older):
    good = probe_expiries(False)
    for passwords, expiries, skewed, previous in (
        ({**PASSWORDS, "host": "x'; DROP"}, good, False, [older]),
        ({"writer": "a" * 64}, good, False, [older]),
        (PASSWORDS, {**good, "host": good["host"] + 1}, False, [older]),
        (PASSWORDS, {**good, "host": "1"}, True, [older]),
        (PASSWORDS, good, 0, [older]),
        (PASSWORDS, good, False, None),
        (PASSWORDS, good, False, []),
    ):
        with pytest.raises((RuntimeError, ValueError)):
            statements.arm_refusal_probe_sql(
                passwords, expiries, skewed=skewed, previous=previous)
