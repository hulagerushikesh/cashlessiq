"""Disposable public CI only: real PG17 alignment, rollback and retained-attempt checks."""

import json
import os
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from scripts import prepare_agent_history_alignment as alignment


def run(*args, check=True, input=None):
    return subprocess.run(args, input=input, text=True, capture_output=True,
                          check=check, timeout=45)


def retained_attempt_rounds(sql, audit, store):
    """Retire three synthetic attempts in turn, each on top of all earlier ones."""
    from ciq_api.agent_single_call_journal import ReviewedCallPin

    from scripts import agent_gcp_full_history as statements
    from scripts import agent_retained_attempt_rounds as rounds

    def accepted(previous):
        query = audit
        if previous is not None:
            query = statements.retired_audit_sql(audit, previous, store)
        return not sql(query, check=False).returncode

    database = rounds.Database(lambda query: sql(query).stdout.strip(), accepted, store,
                               "ciq_history", "")
    now = datetime.now(UTC)
    pin = ReviewedCallPin(
        grant_id=uuid4(), database_id=uuid4(), epoch_id=uuid4(), operation_id=uuid4(),
        submission_id=uuid4(), approval_sha256="a" * 64, binding_sha256="b" * 64,
        request_sha256="c" * 64, config_sha256="d" * 64, source_sha256="e" * 64,
        provider_identity_sha256="f" * 64, hostname="reviewed-account.snowflakecomputing.com",
        starts_at=now, ends_at=now + timedelta(hours=1), reserved_units=20,
        provider_seconds=8, max_tokens=256,
    )
    retained = []
    with tempfile.TemporaryDirectory() as directory:
        for claimed in (True, True, False):
            retained.append(rounds.enroll_after(
                database, rounds.fresh_pin(pin), retained,
                Path(directory) / f"journal-{len(retained)}", claimed=claimed))
            print(f"PASS: attempt {len(retained)} enrolled, admitted and retired on top of "
                  f"{len(retained) - 1} retained; every wrong account refused")
    assert accepted(retained) and not accepted(retained[1:]) and not accepted(None)
    print("PASS: catalog audit accepts exactly the three retained attempts")


def main():
    if (sys.platform != "linux" or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
            or os.environ.get("CIQ_HISTORY_ALIGNMENT_TEST") != "1"):
        raise SystemExit("History alignment requires the opted-in disposable public Linux job")
    identifier = None
    try:
        run("docker", "pull", "postgres:17-bookworm")
        image = json.loads(run("docker", "image", "inspect", "postgres:17-bookworm").stdout)[0]
        assert image["Architecture"] == "amd64"
        digest = image["RepoDigests"][0]
        identifier = run(
            "docker", "run", "-d", "--name", "ciq-alignment-" + uuid4().hex,
            "--network", "none", "--read-only", "--memory", "512m", "--memory-swap", "512m",
            "--cpus", "1", "--pids-limit", "64", "--cap-drop", "ALL",
            *(v for cap in ("SETUID", "SETGID", "CHOWN", "DAC_OVERRIDE", "FOWNER")
              for v in ("--cap-add", cap)), "--security-opt", "no-new-privileges",
            "--tmpfs", "/var/lib/postgresql/data:rw,nosuid,nodev,noexec,size=192m,mode=755",
            "--tmpfs", "/var/run/postgresql:rw,nosuid,nodev,noexec,size=4m,mode=777",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
            "--env", "POSTGRES_PASSWORD=ciq-public-alignment-fixture",
            "--env", "POSTGRES_HOST_AUTH_METHOD=reject",
            "--env", "POSTGRES_INITDB_ARGS=--auth-local=trust --auth-host=reject",
            digest, "-c", "listen_addresses=", "-c", "shared_buffers=16MB",
        ).stdout.strip()
        config = json.loads(run("docker", "inspect", identifier).stdout)[0]
        host = config["HostConfig"]
        assert host["NetworkMode"] == "none" and not host["PortBindings"] and not host["Binds"]
        assert host["ReadonlyRootfs"] and not host["Privileged"]
        assert all(m["Type"] == "tmpfs" for m in config["Mounts"])
        assert host["Memory"] == host["MemorySwap"] == 512 * 1024**2
        assert host["NanoCpus"] == 10**9 and host["PidsLimit"] == 64
        deadline = monotonic() + 30
        # The official entrypoint briefly starts an init-only server and then
        # stops it. Accept only the final exec'd PID 1, not that temporary socket.
        while (run("docker", "exec", identifier, "cat", "/proc/1/comm").stdout.strip()
               != "postgres" or run("docker", "exec", identifier, "pg_isready", "-U", "postgres",
                                    check=False).returncode):
            state = json.loads(run("docker", "inspect", identifier).stdout)[0]["State"]
            assert state["Running"], "disposable PostgreSQL exited before readiness"
            assert monotonic() < deadline
            sleep(0.2)

        def sql(raw, *, database="ciq_history", check=True):
            result = run("docker", "exec", "-i", identifier, "psql", "-X", "-q", "-A", "-t",
                         "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database,
                         input=raw, check=False)
            if check and result.returncode:
                # Exclusively this guarded, public dummy container; no owner data
                # or real credential can reach it. Preserve useful CI diagnostics.
                raise RuntimeError("Public fixture SQL failed: " + result.stderr[:2000])
            return result

        run("docker", "exec", "-u", "postgres", identifier, "/bin/sh", "-c",
            "umask 077; cd /var/lib/postgresql/data; "
            "openssl req -x509 -nodes -newkey rsa:2048 -days 1 "
            "-subj /CN=ciq-public-audit-fixture -keyout server.key -out server.crt")
        sql("ALTER SYSTEM SET ssl='on';", database="postgres")
        sql("SELECT pg_reload_conf();", database="postgres")
        deadline = monotonic() + 5
        while sql("SHOW ssl;", database="postgres").stdout.strip() != "on":
            assert monotonic() < deadline
            sleep(0.2)

        sql("CREATE DATABASE ciq_history;", database="postgres")
        source = alignment.review.committed_files(alignment.REVISION)
        for name in alignment.TEMPLATES:
            sql(source[f"deploy/agent-history/{name}.sql"].decode().format(
                history=alignment.OLD, owner=alignment.OWNER))
        sql("""
REVOKE ALL ON DATABASE ciq_history FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE ROLE ciq_history_writer NOLOGIN NOINHERIT VALID UNTIL '-infinity';
CREATE ROLE ciq_history_recovery NOLOGIN NOINHERIT VALID UNTIL '-infinity';
CREATE ROLE ciq_history_host NOLOGIN NOINHERIT VALID UNTIL '-infinity';
GRANT USAGE ON SCHEMA ciq_history TO ciq_history_writer,ciq_history_recovery,ciq_history_host;
GRANT EXECUTE ON FUNCTION ciq_history.connection(uuid,text,text),
 ciq_history.credential_lease(uuid,text,text,bigint),
 ciq_history.checkpoint_open(text,uuid,text,bigint,text),
 ciq_history.checkpoint_close(text,uuid,text,bigint,text,text)
 TO ciq_history_writer,ciq_history_recovery,ciq_history_host;
GRANT EXECUTE ON FUNCTION ciq_history.append(text,uuid,text,text) TO ciq_history_writer;
GRANT EXECUTE ON FUNCTION ciq_history.fence(text,uuid),ciq_history.latest(text,uuid)
 TO ciq_history_recovery;
GRANT EXECUTE ON FUNCTION ciq_history.host(text,uuid,text,text,text) TO ciq_history_host;
INSERT INTO ciq_history.installation SELECT 1,oid,datname,gen_random_uuid(),false
 FROM pg_database WHERE datname=current_database();
INSERT INTO ciq_history.principal SELECT c,oid,rolname,false
 FROM (VALUES ('writer'),('recovery'),('host')) x(c)
 JOIN pg_roles ON rolname='ciq_history_'||c;
""")
        enrollment = json.loads(sql("""
SELECT jsonb_build_object('installation',jsonb_build_object(
 'installation',(SELECT to_jsonb(i) FROM ciq_history.installation i),
 'principals',(SELECT jsonb_agg(to_jsonb(p) ORDER BY channel) FROM ciq_history.principal p),
 'database_system_identifier',(SELECT system_identifier::text FROM pg_control_system()),
 'server_version_num','170012'));
""").stdout)
        # The template contract is PG17, not the mutable image's current patch.
        # Use the actual running version in this disposable fixture's SQL guard.
        version = sql("SHOW server_version_num;").stdout.strip()
        assert 170000 <= int(version) < 180000
        def actual_version(query):
            return query.replace(
            "current_setting('server_version_num') <> '170012'",
            "current_setting('server_version_num') <> '" + version + "'", 1)
        prepared = actual_version(alignment.render(enrollment))
        audit_original = actual_version(alignment.audit(enrollment, alignment.OLD))
        audit_aligned = actual_version(alignment.audit(enrollment, alignment.NEW))

        # Each failed transaction must leave the fixture byte-for-byte unchanged.
        # State is introduced only in the same failed transaction, never by reset.
        faults = {
            "wrong-store": prepared.replace(enrollment["installation"]["installation"]["store_id"],
                                             str(uuid4())),
            "enabled-installation": prepared.replace("SET LOCAL lock_timeout=",
                "UPDATE ciq_history.installation SET enabled=true;\nSET LOCAL lock_timeout=", 1),
            "credential-issued": prepared.replace("SET LOCAL lock_timeout=",
                "ALTER ROLE ciq_history_writer LOGIN PASSWORD 'DUMMY-ciq-not-a-secret';\n"
                "SET LOCAL lock_timeout=", 1),
            "retained-attempt": prepared.replace("SET LOCAL lock_timeout=",
                "INSERT INTO ciq_history.attempt(operation_id,pin) "
                "VALUES(gen_random_uuid(),'DUMMY');\nSET LOCAL lock_timeout=", 1),
            "function-drift": prepared.replace("SET LOCAL lock_timeout=",
                "CREATE OR REPLACE FUNCTION ciq_history._record_guard() RETURNS trigger "
                "LANGUAGE plpgsql AS 'BEGIN RETURN OLD; END;';\nSET LOCAL lock_timeout=", 1),
            "target-collision": prepared.replace("SET LOCAL lock_timeout=",
                "CREATE SCHEMA ciq_agent_history;\nSET LOCAL lock_timeout=", 1),
        }
        def catalog(namespace):
            return json.loads(sql(f"""SELECT jsonb_build_object(
 'schema',(SELECT oid::text||':'||nspowner::text||':'||coalesce(nspacl::text,'')
    FROM pg_namespace WHERE nspname='{namespace}'),
 'functions',(SELECT jsonb_agg(jsonb_build_array(
    p.oid,p.proname,p.proowner,p.proacl,p.prosrc) ORDER BY p.proname)
    FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='{namespace}'),
 'tables',(SELECT jsonb_agg(jsonb_build_array(c.oid,c.relname,c.relowner,c.relacl)
    ORDER BY c.relname) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='{namespace}' AND c.relkind='r'),
 'roles',(SELECT jsonb_agg(jsonb_build_array(oid,rolname,rolcanlogin,rolpassword,
    rolvaliduntil) ORDER BY rolname) FROM pg_authid WHERE rolname LIKE 'ciq_history_%'),
 'installation',(SELECT to_jsonb(i) FROM {namespace}.installation i),
 'principals',(SELECT jsonb_agg(to_jsonb(p) ORDER BY channel)
    FROM {namespace}.principal p));""").stdout)

        before = catalog(alignment.OLD)
        assert sql(audit_aligned, check=False).returncode
        sql(audit_original)
        assert catalog(alignment.OLD) == before
        for name, query in faults.items():
            refused = sql(query, check=False)
            assert refused.returncode and "inactive_history_alignment_denied" in refused.stderr
            assert catalog(alignment.OLD) == before
            assert sql("SELECT to_regnamespace('ciq_agent_history') IS NULL;").stdout.strip() == "t"
            print("PASS: inactive schema correction refuses " + name + "; transaction rolled back")
        sql(prepared)
        after = catalog(alignment.NEW)
        assert {k:v for k,v in before.items() if k != 'functions'} == {
            k:v for k,v in after.items() if k != 'functions'}
        assert [row[:4] for row in before['functions']] == [row[:4] for row in after['functions']]
        assert all('ciq_history.' not in row[4] for row in after['functions'])
        assert {row[1]: alignment.hashlib.sha256(row[4].encode()).hexdigest()
                for row in after['functions']} == {
                    name:v[1] for name,v in alignment.definitions(alignment.NEW).items()}
        sql("""DO $probe$ BEGIN
 BEGIN PERFORM ciq_agent_history.connection(gen_random_uuid(),'writer',repeat('a',64));
 RAISE EXCEPTION 'disabled connection unexpectedly allowed';
 -- connection() uses SELECT INTO STRICT; disabled installation yields P0002.
 EXCEPTION WHEN no_data_found THEN NULL; END;
END; $probe$;""")
        assert sql(prepared, check=False).returncode  # No repeat, repair or re-enrollment.
        assert sql(audit_original, check=False).returncode
        sql(audit_aligned)
        sql("GRANT EXECUTE ON FUNCTION ciq_agent_history.host(text,uuid,text,text,text) "
            "TO ciq_history_writer;")
        assert sql(audit_aligned, check=False).returncode
        sql("REVOKE EXECUTE ON FUNCTION ciq_agent_history.host(text,uuid,text,text,text) "
            "FROM ciq_history_writer;")
        sql(audit_aligned)
        assert catalog(alignment.NEW) == after
        print("PASS: separate read-only audits accept only the selected inactive namespace;"
              " wrong-state and extra function grant refused")
        print("PASS: alignment preserves original OIDs/ACLs/disabled state; "
              "all 13 bodies use fixed namespace; disabled connector denies; repeat refuses")
        retained_attempt_rounds(sql, audit_aligned,
                                enrollment["installation"]["installation"]["store_id"])
        print("SCOPE: public disconnected PG17 fixture only; "
              "GCP unchanged; live acceptance pending")
    finally:
        if identifier:
            run("docker", "rm", "-f", identifier)
            print("PASS: invocation-owned network-none PG17 container removed")


if __name__ == "__main__":
    main()
