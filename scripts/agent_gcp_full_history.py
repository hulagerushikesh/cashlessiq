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
        prior, proof = retired_guard(previous, store)
        require(prior != operation)
        initial = f"""{proof}
 AND (SELECT count(*)=1 FROM {SCHEMA}.attempt)
 AND (SELECT count(*)={len(previous['records'])} FROM {SCHEMA}.record)
 AND (SELECT count(*)=1 FROM {SCHEMA}.consent)
 AND (SELECT count(*)={previous['claims']} FROM {SCHEMA}.host_claim)
 AND (SELECT count(*)=1 FROM {SCHEMA}.checkpoint)"""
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
    if previous is None:
        total_attempts, prior_records, prior_claims, proof = 1, 0, 0, "true"
    else:
        prior, proof = retired_guard(previous, previous["installation"]["store_id"])
        require(prior != operation)
        total_attempts = 2
        prior_records, prior_claims = len(previous["records"]), previous["claims"]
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
 OR NOT ({proof})
 OR (SELECT count(*) FROM {SCHEMA}.attempt)<>{total_attempts}
 OR NOT (SELECT count(*)=1 AND bool_and(enabled AND fenced={fenced} AND pin={raw})
         FROM {SCHEMA}.attempt WHERE operation_id='{operation}')
 OR NOT (SELECT count(*)=1 AND bool_and(enabled={consent}) FROM {SCHEMA}.consent
         WHERE operation_id='{operation}')
 OR (SELECT count(*) FROM {SCHEMA}.consent)<>{total_attempts}
 OR (SELECT count(*) FROM {SCHEMA}.record WHERE operation_id='{operation}')<>{records}
 OR (SELECT count(*) FROM {SCHEMA}.record)<>{records + prior_records}
 OR (SELECT count(*) FROM {SCHEMA}.host_claim WHERE operation_id='{operation}')<>{int(recovery)}
 OR (SELECT count(*) FROM {SCHEMA}.host_claim)<>{int(recovery) + prior_claims}
 OR NOT (to_timestamp({expiry})-clock_timestamp()
         BETWEEN interval '45 seconds' AND interval '120 seconds')
 THEN RAISE EXCEPTION 'synthetic admission refused'; END IF;
END $guard$;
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
    if previous is None:
        maximum, old_records, old_claims, proof = 1, 0, 0, "true"
    else:
        prior, proof = retired_guard(previous, store)
        require(prior != operation)
        maximum, old_records, old_claims = 2, len(previous["records"]), previous["claims"]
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
 OR NOT ({proof})
 OR (SELECT count(*) FROM {SCHEMA}.attempt)<>{maximum}
 OR (SELECT count(*) FROM {SCHEMA}.consent)<>{maximum}
 OR (SELECT count(*) FROM {SCHEMA}.checkpoint)<>{maximum}
 OR NOT (SELECT count(*)=1 AND bool_and(fenced AND pin={raw}) FROM {SCHEMA}.attempt {scoped})
 OR NOT (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.consent {scoped})
 OR (SELECT count(*) FROM {SCHEMA}.checkpoint {scoped})<>1
 OR (SELECT count(*) FROM {SCHEMA}.record {scoped}) NOT BETWEEN 1 AND 3
 OR (SELECT count(*) FROM {SCHEMA}.host_claim {scoped})>1
 OR (SELECT count(*) FROM {SCHEMA}.record)<>
     (SELECT count(*)+{old_records} FROM {SCHEMA}.record {scoped})
 OR (SELECT count(*) FROM {SCHEMA}.host_claim)<>
     (SELECT count(*)+{old_claims} FROM {SCHEMA}.host_claim {scoped})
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
    if previous is None:
        maximum, proof = 1, "true"
    else:
        prior, proof = retired_guard(previous, previous["installation"]["store_id"])
        require(prior != operation)
        maximum = 2
    return f"""BEGIN;
UPDATE {SCHEMA}.consent SET enabled=false WHERE operation_id=(
 SELECT operation_id FROM {SCHEMA}.attempt WHERE pin={raw});
UPDATE {SCHEMA}.attempt SET fenced=true WHERE pin={raw} AND NOT fenced;
COMMIT;
SELECT (SELECT count(*)=1 AND bool_and(fenced AND pin={raw}) FROM {SCHEMA}.attempt
     WHERE operation_id='{operation}')
 AND (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.consent
     WHERE operation_id='{operation}')
 AND (SELECT count(*)={maximum} FROM {SCHEMA}.attempt)
 AND (SELECT count(*)={maximum} FROM {SCHEMA}.consent)
 AND ({proof});
"""


def retire_sql(previous=None):
    if previous is None:
        maximum, proof = 1, "true"
    else:
        _, proof = retired_guard(previous, previous["installation"]["store_id"])
        maximum = 2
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
 AND (SELECT count(*)<={maximum} FROM {SCHEMA}.attempt)
 AND ({proof});
"""
