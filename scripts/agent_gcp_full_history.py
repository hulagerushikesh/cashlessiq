"""Render bounded synthetic history enrollment, credential and retirement SQL.

Executed only through the separately authenticated history administrator's
local socket after the exact original inactive audit. No live connection,
provider permission, credential files or cloud operation in this module.
"""

import base64
import hashlib
import json
import re
from datetime import UTC, datetime
from typing import NamedTuple
from uuid import UUID

from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_recovery import retained_history

SCHEMA = "ciq_agent_history"
ROLES = ("writer", "recovery", "host")
ROLE_LIST = "'ciq_history_writer','ciq_history_recovery','ciq_history_host'"
DISARMED = (
    f"(SELECT count(*)=3 AND bool_and(NOT rolcanlogin AND rolpassword IS NULL "
    f"AND rolvaliduntil='-infinity'::timestamptz) FROM pg_authid WHERE rolname IN ({ROLE_LIST}))"
)
ERROR = "bounded synthetic history fixture refused"


def require(value):
    if not value:
        raise ValueError(ERROR)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def literal(value):
    return (
        "convert_from(decode('" + base64.b64encode(value.encode()).decode() + "','base64'),'UTF8')"
    )


def selection(doc, approval_sha256):
    require(
        type(doc) is dict
        and set(doc) == {"pin", "record", "ready_sha256", "pin_sha256"}
        and type(doc["pin"]) is str
        and len(doc["pin"].encode()) <= 4096
        and type(doc["record"]) is str
        and len(doc["record"].encode()) <= 4096
    )
    pin = ReviewedCallPin.model_validate_json(doc["pin"])
    require(
        pin.canonical() == doc["pin"]
        and pin.protocol == "prepared-single-provider-call-v2"
        and pin.hostname == "reviewed-account.snowflakecomputing.com"
        and pin.address_ipv4 == "1.1.1.1"
        and pin.approval_sha256 == approval_sha256
        and digest(pin.canonical().encode()) == doc["pin_sha256"]
        and digest(doc["record"].encode()) == doc["ready_sha256"]
    )
    require(retained_history(doc["record"].encode(), doc["ready_sha256"], pin).phase == "ready")
    return pin


def retired_guard(evidence, store):
    """Select the exact previously captured, terminal synthetic attempt."""
    require(type(evidence) is dict and evidence["installation"]["store_id"] == store
            and evidence["installation"]["enabled"] is False
            and evidence["consent"] is False and evidence["claims"] in (0, 1))
    attempt, records, checkpoint = evidence["attempt"], evidence["records"], evidence["checkpoint"]
    pin = ReviewedCallPin.model_validate_json(attempt["pin"])
    operation = str(pin.operation_id)
    require(attempt["pin"] == pin.canonical() and attempt["operation_id"] == operation
            and attempt["fenced"] is True and type(records) is list and 1 <= len(records) <= 3
            and attempt["sequence"] == len(records)
            and attempt["head_sha256"] == records[-1]["sha256"]
            and type(checkpoint["sequence"]) is int and checkpoint["sequence"] >= 0
            and re.fullmatch(r"[a-f0-9]{64}", checkpoint["epoch"])
            and checkpoint["transaction_open"] is False and checkpoint["used"] is False)
    phases = []
    for index, item in enumerate(records, 1):
        require(item["operation_id"] == operation and item["sequence"] == index)
        phases.append(retained_history(item["raw"].encode(), item["sha256"], pin).phase)
    require(phases == ["ready", "issued", "observed"][:len(records)])
    attempt_json = literal(json.dumps(attempt, sort_keys=True, separators=(",", ":")))
    records_json = literal(json.dumps(records, sort_keys=True, separators=(",", ":")))
    return operation, f"""(
 (SELECT to_jsonb(a) FROM {SCHEMA}.attempt a WHERE operation_id='{operation}')
     IS NOT DISTINCT FROM ({attempt_json})::jsonb
 AND (SELECT jsonb_agg(to_jsonb(r) ORDER BY sequence) FROM {SCHEMA}.record r
     WHERE operation_id='{operation}') IS NOT DISTINCT FROM ({records_json})::jsonb
 AND (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.consent
     WHERE operation_id='{operation}')
 AND (SELECT count(*)={evidence['claims']} FROM {SCHEMA}.host_claim
     WHERE operation_id='{operation}')
 AND (SELECT count(*)=1 AND bool_and(sequence={checkpoint['sequence']}
     AND epoch='{checkpoint['epoch']}' AND opened_xid IS NULL AND NOT used)
     FROM {SCHEMA}.checkpoint WHERE operation_id='{operation}'))"""


class Retained(NamedTuple):
    attempts: int
    records: int
    claims: int
    proof: str


def retained_attempts(previous, store=None, operation=None):
    """Prove every retired attempt still in the database, and count them exactly.

    `previous` is None, one captured history, or a list of them. Nothing deletes a
    retired attempt, so a list that leaves one out must be refused by the counts:
    on 24 December 2026 a live audit stopped because only the newest was passed.
    """
    if previous is None:
        return Retained(0, 0, 0, "true")
    histories = [previous] if type(previous) is dict else previous
    require(type(histories) is list and histories)
    store = store or histories[0]["installation"]["store_id"]
    guards = [retired_guard(item, store) for item in histories]
    operations = {prior for prior, _ in guards}
    require(len(operations) == len(guards) and operation not in operations)
    return Retained(
        len(histories),
        sum(len(item["records"]) for item in histories),
        sum(item["claims"] for item in histories),
        "\n AND ".join(proof for _, proof in guards),
    )


EMPTY_HISTORY = f"""OR EXISTS(SELECT 1 FROM {SCHEMA}.attempt) \
OR EXISTS(SELECT 1 FROM {SCHEMA}.record)
    OR EXISTS(SELECT 1 FROM {SCHEMA}.consent) OR EXISTS(SELECT 1 FROM {SCHEMA}.host_claim)
    OR EXISTS(SELECT 1 FROM {SCHEMA}.checkpoint)"""


def retired_audit_sql(audit, previous, store):
    """Turn the empty-history catalog audit into one for the retained attempts."""
    prior = retained_attempts(previous, store)
    require(prior.attempts and audit.count(EMPTY_HISTORY) == 1)
    return audit.replace(EMPTY_HISTORY, f"""OR NOT ({prior.proof})
    OR (SELECT count(*) FROM {SCHEMA}.attempt)<>{prior.attempts}
    OR (SELECT count(*) FROM {SCHEMA}.record)<>{prior.records}
    OR (SELECT count(*) FROM {SCHEMA}.consent)<>{prior.attempts}
    OR (SELECT count(*) FROM {SCHEMA}.host_claim)<>{prior.claims}
    OR (SELECT count(*) FROM {SCHEMA}.checkpoint)<>{prior.attempts}""")


def seed_sql(pin, record, store, epoch, *, previous=None):
    store = str(UUID(str(store)))
    require(pin.database_id != UUID(store) and re.fullmatch(r"[a-f0-9]{64}", epoch))
    raw, sha = literal(pin.canonical()), digest(record.encode())
    value, operation = literal(record), str(pin.operation_id)
    require(retained_history(record.encode(), sha, pin).phase == "ready")
    if previous is None:
        initial = f"""NOT EXISTS(SELECT 1 FROM {SCHEMA}.attempt)
 AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.record)
 AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.consent)
 AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.host_claim)
 AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.checkpoint)"""
    else:
        prior = retained_attempts(previous, store, operation)
        initial = f"""{prior.proof}
 AND (SELECT count(*)={prior.attempts} FROM {SCHEMA}.attempt)
 AND (SELECT count(*)={prior.records} FROM {SCHEMA}.record)
 AND (SELECT count(*)={prior.attempts} FROM {SCHEMA}.consent)
 AND (SELECT count(*)={prior.claims} FROM {SCHEMA}.host_claim)
 AND (SELECT count(*)={prior.attempts} FROM {SCHEMA}.checkpoint)"""
    return f"""BEGIN;
DO $guard$
BEGIN
 IF NOT {DISARMED}
 OR NOT (SELECT count(*)=1 AND bool_and(NOT enabled AND store_id='{store}'::uuid)
         FROM {SCHEMA}.installation)
 OR NOT (SELECT count(*)=3 AND bool_and(NOT enabled) FROM {SCHEMA}.principal)
 OR NOT ({initial})
 THEN RAISE EXCEPTION 'initial synthetic history refused'; END IF;
END $guard$;
UPDATE {SCHEMA}.installation SET enabled=true WHERE slot=1;
UPDATE {SCHEMA}.principal SET enabled=true;
INSERT INTO {SCHEMA}.attempt(operation_id,pin,enabled,fenced,sequence,head_sha256)
 VALUES ('{operation}',{raw},true,false,1,'{sha}');
INSERT INTO {SCHEMA}.record(operation_id,sequence,raw,sha256)
 VALUES ('{operation}',1,{value},'{sha}');
INSERT INTO {SCHEMA}.consent(operation_id,enabled) VALUES ('{operation}',true);
INSERT INTO {SCHEMA}.checkpoint(operation_id,epoch) VALUES ('{operation}','{epoch}');
COMMIT;
SELECT {SCHEMA}._checkpoint_state({raw},'{store}');
"""


def arm_sql(pin, passwords, expiry, *, recovery, previous=None):
    require(
        set(passwords) == set(ROLES)
        and all(re.fullmatch(r"[0-9a-f]{64}", p) for p in passwords.values())
        and type(expiry) is int
        and 1 <= expiry <= 253402300799
        and type(recovery) is bool
    )
    until = datetime.fromtimestamp(expiry, UTC).isoformat()
    raw = literal(pin.canonical())
    fenced = "true" if recovery else "false"
    consent = "false" if recovery else "true"
    records = 3 if recovery else 1
    operation = str(pin.operation_id)
    prior = retained_attempts(previous, operation=operation)
    total_attempts = prior.attempts + 1
    roles = "\n".join(
        f"ALTER ROLE ciq_history_{role} LOGIN PASSWORD '{passwords[role]}' VALID UNTIL '{until}';"
        for role in ROLES
    )
    return f"""BEGIN;
DO $guard$
BEGIN
 IF current_setting('listen_addresses') <> '10.42.0.3'
 OR current_setting('password_encryption') <> 'scram-sha-256'
 OR NOT {DISARMED}
 OR NOT (SELECT count(*)=1 AND bool_and(enabled) FROM {SCHEMA}.installation)
 OR NOT (SELECT count(*)=3 AND bool_and(enabled) FROM {SCHEMA}.principal)
 OR NOT ({prior.proof})
 OR (SELECT count(*) FROM {SCHEMA}.attempt)<>{total_attempts}
 OR NOT (SELECT count(*)=1 AND bool_and(enabled AND fenced={fenced} AND pin={raw})
         FROM {SCHEMA}.attempt WHERE operation_id='{operation}')
 OR NOT (SELECT count(*)=1 AND bool_and(enabled={consent}) FROM {SCHEMA}.consent
         WHERE operation_id='{operation}')
 OR (SELECT count(*) FROM {SCHEMA}.consent)<>{total_attempts}
 OR (SELECT count(*) FROM {SCHEMA}.record WHERE operation_id='{operation}')<>{records}
 OR (SELECT count(*) FROM {SCHEMA}.record)<>{records + prior.records}
 OR (SELECT count(*) FROM {SCHEMA}.host_claim WHERE operation_id='{operation}')<>{int(recovery)}
 OR (SELECT count(*) FROM {SCHEMA}.host_claim)<>{int(recovery) + prior.claims}
 OR NOT (to_timestamp({expiry})-clock_timestamp()
         BETWEEN interval '45 seconds' AND interval '120 seconds')
 THEN RAISE EXCEPTION 'synthetic admission refused'; END IF;
END $guard$;
{roles}
COMMIT;
"""


def arm_refusal_probe_sql(passwords, expiries, *, skewed, previous):
    """Open the three logins with no attempt enrolled, for the failure probe only.

    Nothing can be published: every attempt stays fenced and every consent denied.
    The guard is for one phase at a time, so each phase starts from full retirement.
    `skewed` gives writer/recovery/host an expiry too far away, already past and too near;
    otherwise all three share one expiry inside the ordinary window.
    """
    require(
        set(passwords) == set(expiries) == set(ROLES)
        and all(re.fullmatch(r"[0-9a-f]{64}", p) for p in passwords.values())
        and all(type(e) is int and 1 <= e <= 253402300799 for e in expiries.values())
        and type(skewed) is bool
        and (skewed or len(set(expiries.values())) == 1)
        and previous is not None
    )
    prior = retained_attempts(previous)
    windows = (
        {"writer": (150, 240), "recovery": (-600, -5), "host": (20, 44)}
        if skewed
        else dict.fromkeys(ROLES, (45, 120))
    )
    timing = "\n".join(
        f""" OR NOT (to_timestamp({expiries[role]})-clock_timestamp()
         BETWEEN interval '{low} seconds' AND interval '{high} seconds')"""
        for role, (low, high) in windows.items()
    )
    roles = "\n".join(
        f"ALTER ROLE ciq_history_{role} LOGIN PASSWORD '{passwords[role]}' VALID UNTIL "
        f"'{datetime.fromtimestamp(expiries[role], UTC).isoformat()}';"
        for role in ROLES
    )
    return f"""BEGIN;
DO $guard$
BEGIN
 IF current_setting('listen_addresses') <> '10.42.0.3'
 OR current_setting('password_encryption') <> 'scram-sha-256'
 OR NOT {DISARMED}
 OR NOT (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.installation)
 OR NOT (SELECT count(*)=3 AND bool_and(NOT enabled) FROM {SCHEMA}.principal)
 OR EXISTS(SELECT 1 FROM {SCHEMA}.attempt WHERE NOT fenced)
 OR EXISTS(SELECT 1 FROM {SCHEMA}.consent WHERE enabled)
 OR NOT ({prior.proof})
 OR (SELECT count(*) FROM {SCHEMA}.attempt)<>{prior.attempts}
 OR (SELECT count(*) FROM {SCHEMA}.record)<>{prior.records}
 OR (SELECT count(*) FROM {SCHEMA}.consent)<>{prior.attempts}
 OR (SELECT count(*) FROM {SCHEMA}.host_claim)<>{prior.claims}
 OR (SELECT count(*) FROM {SCHEMA}.checkpoint)<>{prior.attempts}
{timing}
 THEN RAISE EXCEPTION 'failure probe admission refused'; END IF;
END $guard$;
UPDATE {SCHEMA}.installation SET enabled=true WHERE slot=1;
UPDATE {SCHEMA}.principal SET enabled=true;
{roles}
COMMIT;
"""


def readback_sql(pin, store):
    raw, store = literal(pin.canonical()), str(UUID(str(store)))
    operation = str(pin.operation_id)
    return f"""SELECT jsonb_build_object(
 'checkpoint',{SCHEMA}._checkpoint_state({raw},'{store}'),
 'fenced',(SELECT fenced FROM {SCHEMA}.attempt WHERE pin={raw}),
 'consent',(SELECT enabled FROM {SCHEMA}.consent WHERE operation_id='{operation}'),
 'claims',(SELECT count(*) FROM {SCHEMA}.host_claim WHERE operation_id='{operation}'),
 'records',(SELECT count(*) FROM {SCHEMA}.record WHERE operation_id='{operation}'),
 'record',(SELECT raw FROM {SCHEMA}.record WHERE operation_id='{operation}'
     ORDER BY sequence DESC LIMIT 1),
 'record_sha256',(SELECT sha256 FROM {SCHEMA}.record WHERE operation_id='{operation}'
     ORDER BY sequence DESC LIMIT 1));
"""


def retired_evidence_sql(pin, store, database_oid, system_identifier, *, previous=None):
    """Read the retained failed attempt over an independently disabled SQL socket."""
    raw, store = literal(pin.canonical()), str(UUID(str(store)))
    require(type(database_oid) is int and 0 < database_oid < 2**32
            and re.fullmatch(r"[0-9]{1,20}", system_identifier))
    operation = str(pin.operation_id)
    prior = retained_attempts(previous, store, operation)
    total = prior.attempts + 1
    scoped = f"WHERE operation_id='{operation}'"
    return f"""BEGIN READ ONLY;
SET LOCAL statement_timeout='10s';
SET LOCAL lock_timeout='1s';
DO $guard$
BEGIN
 IF session_user<>'postgres' OR current_user<>'postgres'
 OR current_database()<>'ciq_history' OR current_setting('listen_addresses')<>''
 OR (SELECT oid FROM pg_database WHERE datname=current_database())<>{database_oid}
 OR (SELECT system_identifier::text FROM pg_control_system())<>'{system_identifier}'
 OR NOT {DISARMED}
 OR NOT (SELECT count(*)=1 AND bool_and(NOT enabled AND store_id='{store}'::uuid
     AND database_oid={database_oid} AND database_name='ciq_history') FROM {SCHEMA}.installation)
 OR NOT (SELECT count(*)=3 AND bool_and(NOT enabled) FROM {SCHEMA}.principal)
 OR NOT ({prior.proof})
 OR (SELECT count(*) FROM {SCHEMA}.attempt)<>{total}
 OR (SELECT count(*) FROM {SCHEMA}.consent)<>{total}
 OR (SELECT count(*) FROM {SCHEMA}.checkpoint)<>{total}
 OR NOT (SELECT count(*)=1 AND bool_and(fenced AND pin={raw}) FROM {SCHEMA}.attempt {scoped})
 OR NOT (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.consent {scoped})
 OR (SELECT count(*) FROM {SCHEMA}.checkpoint {scoped})<>1
 OR (SELECT count(*) FROM {SCHEMA}.record {scoped}) NOT BETWEEN 1 AND 3
 OR (SELECT count(*) FROM {SCHEMA}.host_claim {scoped})>1
 OR (SELECT count(*) FROM {SCHEMA}.record)<>
     (SELECT count(*)+{prior.records} FROM {SCHEMA}.record {scoped})
 OR (SELECT count(*) FROM {SCHEMA}.host_claim)<>
     (SELECT count(*)+{prior.claims} FROM {SCHEMA}.host_claim {scoped})
 THEN RAISE EXCEPTION 'retired synthetic evidence refused'; END IF;
END $guard$;
SELECT jsonb_build_object(
 'installation',(SELECT to_jsonb(i) FROM {SCHEMA}.installation i),
 'principals',(SELECT jsonb_agg(to_jsonb(p) ORDER BY channel) FROM {SCHEMA}.principal p),
 'attempt',(SELECT to_jsonb(a) FROM {SCHEMA}.attempt a {scoped}),
 'records',(SELECT jsonb_agg(to_jsonb(r) ORDER BY sequence) FROM {SCHEMA}.record r {scoped}),
 'consent',(SELECT enabled FROM {SCHEMA}.consent {scoped}),
 'claims',(SELECT count(*) FROM {SCHEMA}.host_claim {scoped}),
 'checkpoint',(SELECT jsonb_build_object('sequence',sequence,'epoch',epoch,
     'transaction_open',opened_xid IS NOT NULL,'used',used) FROM {SCHEMA}.checkpoint {scoped}));
ROLLBACK;
"""


def disarm_sql():
    roles = "\n".join(
        f"ALTER ROLE ciq_history_{role} NOLOGIN PASSWORD NULL VALID UNTIL '-infinity';"
        for role in ROLES
    )
    return f"BEGIN;\n{roles}\nCOMMIT;\nSELECT {DISARMED};\n"


def deny_consent_sql(pin, *, previous=None):
    raw = literal(pin.canonical())
    operation = str(pin.operation_id)
    prior = retained_attempts(previous, operation=operation)
    total = prior.attempts + 1
    return f"""BEGIN;
UPDATE {SCHEMA}.consent SET enabled=false WHERE operation_id=(
 SELECT operation_id FROM {SCHEMA}.attempt WHERE pin={raw});
UPDATE {SCHEMA}.attempt SET fenced=true WHERE pin={raw} AND NOT fenced;
COMMIT;
SELECT (SELECT count(*)=1 AND bool_and(fenced AND pin={raw}) FROM {SCHEMA}.attempt
     WHERE operation_id='{operation}')
 AND (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.consent
     WHERE operation_id='{operation}')
 AND (SELECT count(*)={total} FROM {SCHEMA}.attempt)
 AND (SELECT count(*)={total} FROM {SCHEMA}.consent)
 AND ({prior.proof});
"""


def retire_sql(previous=None):
    # Cleanup also runs when no new attempt was enrolled, hence the upper bound.
    prior = retained_attempts(previous)
    roles = "\n".join(
        f"ALTER ROLE ciq_history_{role} NOLOGIN PASSWORD NULL VALID UNTIL '-infinity';"
        for role in ROLES
    )
    return f"""BEGIN;
UPDATE {SCHEMA}.installation SET enabled=false WHERE slot=1 AND enabled;
UPDATE {SCHEMA}.principal SET enabled=false WHERE enabled;
UPDATE {SCHEMA}.consent SET enabled=false WHERE enabled;
UPDATE {SCHEMA}.attempt SET fenced=true WHERE NOT fenced;
{roles}
COMMIT;
SELECT {DISARMED}
 AND (SELECT count(*)=3 AND bool_and(NOT enabled) FROM {SCHEMA}.principal)
 AND (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.installation)
 AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.attempt WHERE NOT fenced)
 AND NOT EXISTS(SELECT 1 FROM {SCHEMA}.consent WHERE enabled)
 AND (SELECT count(*)<={prior.attempts + 1} FROM {SCHEMA}.attempt)
 AND ({prior.proof});
"""
