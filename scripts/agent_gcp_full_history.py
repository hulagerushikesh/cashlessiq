"""Render bounded synthetic history enrollment, credential and retirement SQL.

Executed only through the separately authenticated history administrator's
local socket after the exact original inactive audit. No live connection,
provider permission, credential files or cloud operation in this module.
"""

import base64
import hashlib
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


def seed_sql(pin, record, store, epoch):
    store = str(UUID(str(store)))
    require(pin.database_id != UUID(store) and re.fullmatch(r"[a-f0-9]{64}", epoch))
    raw, sha = literal(pin.canonical()), digest(record.encode())
    value, operation = literal(record), str(pin.operation_id)
    require(retained_history(record.encode(), sha, pin).phase == "ready")
    return f"""BEGIN;
DO $guard$
BEGIN
 IF NOT {DISARMED}
 OR NOT (SELECT count(*)=1 AND bool_and(NOT enabled AND store_id='{store}'::uuid)
         FROM {SCHEMA}.installation)
 OR NOT (SELECT count(*)=3 AND bool_and(NOT enabled) FROM {SCHEMA}.principal)
 OR EXISTS(SELECT 1 FROM {SCHEMA}.attempt) OR EXISTS(SELECT 1 FROM {SCHEMA}.record)
 OR EXISTS(SELECT 1 FROM {SCHEMA}.consent) OR EXISTS(SELECT 1 FROM {SCHEMA}.host_claim)
 OR EXISTS(SELECT 1 FROM {SCHEMA}.checkpoint)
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


def arm_sql(pin, passwords, expiry, *, recovery):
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
 OR NOT (SELECT count(*)=1 AND bool_and(enabled AND fenced={fenced} AND pin={raw})
         FROM {SCHEMA}.attempt)
 OR NOT (SELECT count(*)=1 AND bool_and(enabled={consent}) FROM {SCHEMA}.consent)
 OR (SELECT count(*) FROM {SCHEMA}.record)<>{records}
 OR (SELECT count(*) FROM {SCHEMA}.host_claim)<>{int(recovery)}
 OR NOT (to_timestamp({expiry})-clock_timestamp()
         BETWEEN interval '45 seconds' AND interval '120 seconds')
 THEN RAISE EXCEPTION 'synthetic admission refused'; END IF;
END $guard$;
{roles}
COMMIT;
"""


def readback_sql(pin, store):
    raw, store = literal(pin.canonical()), str(UUID(str(store)))
    return f"""SELECT jsonb_build_object(
 'checkpoint',{SCHEMA}._checkpoint_state({raw},'{store}'),
 'fenced',(SELECT fenced FROM {SCHEMA}.attempt WHERE pin={raw}),
 'consent',(SELECT enabled FROM {SCHEMA}.consent),
 'claims',(SELECT count(*) FROM {SCHEMA}.host_claim),
 'records',(SELECT count(*) FROM {SCHEMA}.record),
 'record',(SELECT raw FROM {SCHEMA}.record ORDER BY sequence DESC LIMIT 1),
 'record_sha256',(SELECT sha256 FROM {SCHEMA}.record ORDER BY sequence DESC LIMIT 1));
"""


def retired_evidence_sql(pin, store, database_oid, system_identifier):
    """Read the retained failed attempt over an independently disabled SQL socket."""
    raw, store = literal(pin.canonical()), str(UUID(str(store)))
    require(type(database_oid) is int and 0 < database_oid < 2**32
            and re.fullmatch(r"[0-9]{1,20}", system_identifier))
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
 OR NOT (SELECT count(*)=1 AND bool_and(fenced AND pin={raw}) FROM {SCHEMA}.attempt)
 OR NOT (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.consent)
 OR (SELECT count(*) FROM {SCHEMA}.record) NOT BETWEEN 1 AND 3
 OR (SELECT count(*) FROM {SCHEMA}.host_claim)>1
 OR (SELECT count(*) FROM {SCHEMA}.checkpoint)<>1
 THEN RAISE EXCEPTION 'retired synthetic evidence refused'; END IF;
END $guard$;
SELECT jsonb_build_object(
 'installation',(SELECT to_jsonb(i) FROM {SCHEMA}.installation i),
 'principals',(SELECT jsonb_agg(to_jsonb(p) ORDER BY channel) FROM {SCHEMA}.principal p),
 'attempt',(SELECT to_jsonb(a) FROM {SCHEMA}.attempt a),
 'records',(SELECT jsonb_agg(to_jsonb(r) ORDER BY sequence) FROM {SCHEMA}.record r),
 'consent',(SELECT enabled FROM {SCHEMA}.consent),
 'claims',(SELECT count(*) FROM {SCHEMA}.host_claim),
 'checkpoint',(SELECT jsonb_build_object('sequence',sequence,'epoch',epoch,
     'transaction_open',opened_xid IS NOT NULL,'used',used) FROM {SCHEMA}.checkpoint));
ROLLBACK;
"""


def disarm_sql():
    roles = "\n".join(
        f"ALTER ROLE ciq_history_{role} NOLOGIN PASSWORD NULL VALID UNTIL '-infinity';"
        for role in ROLES
    )
    return f"BEGIN;\n{roles}\nCOMMIT;\nSELECT {DISARMED};\n"


def deny_consent_sql(pin):
    raw = literal(pin.canonical())
    return f"""BEGIN;
UPDATE {SCHEMA}.consent SET enabled=false WHERE operation_id=(
 SELECT operation_id FROM {SCHEMA}.attempt WHERE pin={raw});
UPDATE {SCHEMA}.attempt SET fenced=true WHERE pin={raw} AND NOT fenced;
COMMIT;
SELECT (SELECT count(*)=1 AND bool_and(fenced AND pin={raw}) FROM {SCHEMA}.attempt)
 AND (SELECT count(*)=1 AND bool_and(NOT enabled) FROM {SCHEMA}.consent);
"""


def retire_sql():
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
 AND (SELECT count(*)<=1 FROM {SCHEMA}.attempt);
"""
