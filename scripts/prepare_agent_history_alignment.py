"""Render an inactive-only schema correction; never connect, install or execute SQL.

The first private host used ciq_history; the accepted connector uses the fixed
ciq_agent_history namespace. Rename preserves OIDs/ACLs, but PL/pgSQL body text
must also be replaced from the independently pinned original templates.
"""

import argparse
import copy
import hashlib
import json
import re
from pathlib import Path
from uuid import UUID

from scripts import package_agent_review as review

REVISION = "e4974c3dc701c11bd7d1435285937f7c6e285f23"
OLD = "ciq_history"
NEW = "ciq_agent_history"
OWNER = "ciq_history_owner"
TEMPLATES = ("history", "connection", "credential-lease", "authority", "witness")
FUNCTION = re.compile(
    r"^CREATE(?: OR REPLACE)? FUNCTION [\s\S]+?\bAS "
    r"(?P<tag>\$[A-Za-z_]+\$)[\s\S]+?^(?P=tag);", re.M
)
ERROR = "Inactive history alignment unconfirmed; no SQL executed"


def require(value):
    if not value:
        raise ValueError(ERROR)


def definitions(namespace):
    source = review.committed_files(REVISION)
    result = {}
    for name in TEMPLATES:
        raw = source[f"deploy/agent-history/{name}.sql"].decode().format(
            owner=OWNER, history=namespace
        )
        matches = list(FUNCTION.finditer(raw))
        require(len(matches) == len(re.findall(r"^CREATE(?: OR REPLACE)? FUNCTION ", raw, re.M)))
        for item in matches:
            block = item.group()
            name = block.split("(", 1)[0].rsplit(".", 1)[1]
            require(re.fullmatch(r"[a-z_]+", name))
            tag = item["tag"]
            body = block.split("AS " + tag, 1)[1].rsplit(tag + ";", 1)[0]
            # Later witness _context intentionally supersedes history _context.
            result[name] = (block.replace("CREATE FUNCTION ", "CREATE OR REPLACE FUNCTION ", 1),
                            hashlib.sha256(body.encode()).hexdigest())
    require(len(result) == 13)
    return result


def receipt(document):
    require(type(document) is dict)
    doc = copy.deepcopy(document["installation"])
    require(set(doc) == {"installation", "principals", "database_system_identifier",
                         "server_version_num"})
    item = doc["installation"]
    # PostgreSQL to_jsonb(oid) serializes canonical decimal strings; explicit
    # bigint projections in other receipts can instead yield JSON integers.
    def oid(value):
        require(type(value) is int or (type(value) is str
                and re.fullmatch(r"[1-9][0-9]{0,9}", value)))
        result = int(value)
        require(0 < result < 2**32)
        return result

    item["database_oid"] = oid(item["database_oid"])
    require(set(item) == {"slot", "database_oid", "database_name", "store_id", "enabled"}
            and item["slot"] == 1 and item["database_name"] == OLD and item["enabled"] is False
            and type(item["database_oid"]) is int and 0 < item["database_oid"] < 2**32)
    require(str(UUID(item["store_id"])) == item["store_id"] and UUID(item["store_id"]).int != 0)
    require(type(doc["database_system_identifier"]) is str
            and re.fullmatch(r"[1-9][0-9]{0,19}", doc["database_system_identifier"]))
    require(doc["server_version_num"] == "170012")
    principals = doc["principals"]
    require(type(principals) is list and len(principals) == 3)
    require({p["channel"] for p in principals} == {"writer", "recovery", "host"})
    for p in principals:
        p["login_oid"] = oid(p["login_oid"])
        require(set(p) == {"channel", "login_oid", "login_name", "enabled"}
                and p["enabled"] is False and type(p["login_oid"]) is int
                and 0 < p["login_oid"] < 2**32
                and p["login_name"] == "ciq_history_" + p["channel"])
    require(len({p["login_oid"] for p in principals}) == 3)
    return doc


def guard(document, namespace):
    doc = receipt(document)
    item = doc["installation"]
    require(namespace in (OLD, NEW))
    other = NEW if namespace == OLD else OLD
    source = definitions(namespace)
    roles = ",".join("'" + p["login_name"] + "'" for p in doc["principals"])
    identities = " OR ".join(
        f"(p.channel='{p['channel']}' AND p.login_oid={p['login_oid']} "
        f"AND p.login_name='{p['login_name']}' AND NOT p.enabled)"
        for p in doc["principals"]
    )
    source_rows = ",\n".join(f"('{name}','{value[1]}')" for name, value in sorted(source.items()))
    return f"""SET LOCAL lock_timeout='1s';
SET LOCAL statement_timeout='10s';
DO $alignment_guard$
BEGIN
 IF session_user <> 'postgres' OR current_user <> 'postgres'
    OR current_database() <> '{OLD}' OR pg_is_in_recovery()
    OR (SELECT oid FROM pg_database WHERE datname=current_database()) <> {item['database_oid']}
    OR (SELECT system_identifier::text FROM pg_control_system())
         <> '{doc['database_system_identifier']}'
    OR to_regnamespace('{namespace}') IS NULL OR to_regnamespace('{other}') IS NOT NULL
    OR current_setting('server_version_num') <> '170012'
    OR current_setting('listen_addresses') <> ''
    OR EXISTS(SELECT 1 FROM pg_stat_activity WHERE datid=(SELECT oid FROM pg_database
         WHERE datname=current_database()) AND backend_type='client backend'
         AND pid<>pg_backend_pid())
 THEN RAISE EXCEPTION 'inactive_history_alignment_denied'; END IF;
 IF (SELECT count(*) FROM {namespace}.installation) <> 1
    OR NOT EXISTS(SELECT 1 FROM {namespace}.installation WHERE slot=1 AND NOT enabled
         AND database_oid={item['database_oid']} AND database_name='{OLD}'
         AND store_id='{item['store_id']}'::uuid)
    OR (SELECT count(*) FROM {namespace}.principal) <> 3
    OR (SELECT count(*) FROM {namespace}.principal p WHERE {identities}) <> 3
    OR EXISTS(SELECT 1 FROM {namespace}.attempt) OR EXISTS(SELECT 1 FROM {namespace}.record)
    OR EXISTS(SELECT 1 FROM {namespace}.consent) OR EXISTS(SELECT 1 FROM {namespace}.host_claim)
    OR EXISTS(SELECT 1 FROM {namespace}.checkpoint)
    OR (SELECT count(*) FROM pg_authid WHERE rolname IN ({roles}) AND NOT rolcanlogin
         AND rolpassword IS NULL AND rolvaliduntil='-infinity'::timestamptz
         AND NOT rolinherit AND NOT rolsuper AND NOT rolcreatedb AND NOT rolcreaterole
         AND NOT rolreplication AND NOT rolbypassrls) <> 3
    OR EXISTS(SELECT 1 FROM pg_auth_members m JOIN pg_roles r
         ON r.oid=m.member OR r.oid=m.roleid WHERE r.rolname IN ({roles},'{OWNER}'))
    OR NOT EXISTS(SELECT 1 FROM pg_namespace n JOIN pg_roles r ON r.oid=n.nspowner
         WHERE n.nspname='{namespace}' AND r.rolname='{OWNER}' AND NOT r.rolcanlogin
         AND NOT r.rolsuper AND NOT r.rolcreatedb AND NOT r.rolcreaterole
         AND NOT r.rolreplication AND NOT r.rolbypassrls)
 THEN RAISE EXCEPTION 'inactive_history_alignment_denied'; END IF;
 IF (SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
       WHERE n.nspname='{namespace}') <> 13
    OR EXISTS(SELECT 1 FROM (VALUES {source_rows}) AS e(name,sha)
      WHERE NOT EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
        JOIN pg_roles r ON r.oid=p.proowner JOIN pg_language l ON l.oid=p.prolang
        WHERE n.nspname='{namespace}' AND p.proname=e.name AND r.rolname='{OWNER}'
          AND l.lanname='plpgsql' AND p.prokind='f'
          AND encode(sha256(convert_to(p.prosrc,'UTF8')),'hex')=e.sha))
 THEN RAISE EXCEPTION 'inactive_history_alignment_denied'; END IF;
END;
$alignment_guard$;
"""


def render(document):
    new = definitions(NEW)
    return f"""-- PRIVATE rendered administrative input. Preserve original receipts outside backups.
-- No automatic execution, credentials, consent, activation or new witness head.
-- Original source {REVISION}; ONLY the first disabled, empty installation.
BEGIN;
""" + guard(document, OLD) + f"""\
-- Keep original relation/function OIDs and grants. Rename alone would leave stale
-- schema qualifiers INSIDE PL/pgSQL body strings; replace each from pinned source.
ALTER SCHEMA {OLD} RENAME TO {NEW};
""" + "\n\n".join(block for block, _ in new.values()) + "\nCOMMIT;\n"


def audit(document, namespace):
    """Render a socket-only read-only inspection of either known inactive state."""
    common = ("connection", "credential_lease", "checkpoint_open", "checkpoint_close")
    grants = {"writer": ("append",), "recovery": ("fence", "latest"), "host": ("host",)}
    expected = ",\n".join(
        f"('ciq_history_{channel}','{name}')"
        for channel, names in grants.items() for name in (*common, *names)
    )
    return "BEGIN READ ONLY;\n" + guard(document, namespace) + f"""\
DO $audit$
BEGIN
 IF EXISTS(SELECT 1 FROM {namespace}.principal p
      LEFT JOIN pg_authid r ON r.oid=p.login_oid AND r.rolname=p.login_name
      WHERE r.oid IS NULL)
    OR EXISTS(SELECT 1 FROM pg_hba_file_rules
      WHERE error IS NOT NULL OR (type <> 'local' AND auth_method <> 'reject'))
    OR current_setting('ssl') <> 'on'
    OR current_setting('password_encryption') <> 'scram-sha-256'
    OR current_setting('fsync') <> 'on'
    OR current_setting('synchronous_commit') <> 'on'
    OR EXISTS(
      WITH expected(login,command) AS (VALUES {expected}),
      actual AS (
        SELECT r.rolname::text AS login,p.proname::text AS command
        FROM pg_roles r CROSS JOIN pg_proc p
        WHERE r.rolname IN ('ciq_history_writer','ciq_history_recovery','ciq_history_host')
          AND p.pronamespace=to_regnamespace('{namespace}')
          AND has_function_privilege(r.oid,p.oid,'EXECUTE')
      )
      SELECT * FROM expected FULL JOIN actual USING (login,command)
        WHERE expected.login IS NULL OR actual.login IS NULL)
    OR EXISTS(SELECT 1 FROM pg_proc p
      CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
      WHERE p.pronamespace=to_regnamespace('{namespace}')
        AND a.grantee<>p.proowner
        AND (a.is_grantable OR NOT EXISTS(SELECT 1 FROM {namespace}.principal
                                      WHERE login_oid=a.grantee)))
    OR EXISTS(SELECT 1 FROM pg_class c WHERE c.relnamespace=to_regnamespace('{namespace}')
        AND c.relkind='r' AND c.relowner<>(SELECT oid FROM pg_roles WHERE rolname='{OWNER}'))
    OR EXISTS(SELECT 1 FROM pg_class c CROSS JOIN LATERAL
      aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) a
      WHERE c.relnamespace=to_regnamespace('{namespace}') AND c.relkind='r'
        AND a.grantee<>c.relowner)
 THEN RAISE EXCEPTION 'inactive_history_audit_denied'; END IF;
END;
$audit$;
ROLLBACK;
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--audit", choices=(OLD, NEW),
                        help="Render a read-only audit for an explicitly selected namespace")
    args = parser.parse_args()
    try:
        raw = args.receipt.read_bytes()
        require(len(raw) <= 1_000_000)
        document = json.loads(raw)
        sql = audit(document, args.audit) if args.audit else render(document)
        # Exclusive private creation; never replace a plan or accept a symlink.
        import os

        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(sql)
        print("Prepared private inactive-only alignment; no SQL executed or paid resource started.")
    except Exception:
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
