"""Real TLS/SCRAM/enrolled identity, exclusively on the owned disposable PG17 job.

Synthetic certificates/passwords only. This is not off-host provisioning and does
not establish latestness of an independently restored database.
"""

import os
import sys

import pytest

if (
    sys.platform != "linux" or os.environ.get("GITHUB_ACTIONS") != "true"
    or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
    or os.environ.get("CIQ_AGENT_CONTROLLER_TEST") != "1"
    or not os.environ.get("CIQ_AGENT_RECOVERY_CONTAINER")
):
    pytest.skip("Explicit disposable TLS controller job required", allow_module_level=True)

import fcntl
import hashlib
import json
import re
import subprocess
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from psycopg import sql
from sqlalchemy import create_engine, text
from test_agent_controller_capture import EXPECTED
from test_agent_single_call_authority_linux import authority as authority
from test_agent_single_call_authority_linux import enable
from test_agent_single_call_history_store_linux import append, fence
from test_agent_single_call_history_store_linux import store as store

from ciq_api import agent_history_connection as m

PACKAGE = Path(__file__).resolve().parents[3] / "deploy/agent-history/connection.sql"


def run(*args, input=None):
    result = subprocess.run(args, input=input, capture_output=True, timeout=10)
    # Public fixed operation/status only; never print command arguments, paths,
    # generated credentials or arbitrary Docker/OpenSSL diagnostics.
    operation = next((part for part in args if part in {
        "inspect", "cp", "cat", "chown", "chmod", "rm", "req", "x509"}), "command")
    tags = [tag for tag, phrase in (
        ("missing", b"No such file"), ("denied", b"Permission denied"),
        ("container", b"No such container"), ("daemon", b"connect to the Docker daemon"),
        ("readonly", b"Read-only file system"), ("space", b"No space left"))
        if phrase.lower() in result.stderr[:8192].lower()]
    assert result.returncode == 0, ("Disposable TLS setup failed (redacted): "
        +operation+":"+str(result.returncode)+":"+",".join(tags))
    return result.stdout


def fixture_file(identifier, destination, raw):
    """Write only owned dummy TLS/HBA material into existing writable tmpfs.

    Docker archive-copy may refuse a read-only rootfs even for its tmpfs leaves.
    Keep that rootfs read-only; use fixed stdin delivery instead. No key/body is
    put in an argument, environment, log or daemon-side host pathname.
    """
    assert re.fullmatch(r"[a-f0-9]{64}", identifier)
    assert destination == "/var/lib/postgresql/data/pg_hba.conf" or re.fullmatch(
        r"/tmp/ciq-history-tls-[a-f0-9]{32}\.(pem|key)", destination)
    assert type(raw) is bytes and 0 < len(raw) <= 65536
    run("docker", "exec", "-i", "--user", "0", identifier, "sh", "-c",
        'umask 077; cat > "$1"', "ciq-dummy-tls-file", destination, input=raw)


@pytest.fixture(scope="module")
def tls(tmp_path_factory):
    assert os.environ.get("TEST_DATABASE_URL") == EXPECTED
    identifier = os.environ["CIQ_AGENT_RECOVERY_CONTAINER"]
    assert len(identifier) == 64 and all(c in "0123456789abcdef" for c in identifier)
    info = json.loads(run("docker", "inspect", identifier))[0]
    assert info["Id"] == identifier and info["Config"]["Image"] == "postgres:17-bookworm"
    directory = tmp_path_factory.mktemp("ciq-history-tls")
    ca, ca_key, cert, key, csr, ext = [directory / name for name in
        ("ca.pem", "ca.key", "server.pem", "server.key", "server.csr", "extensions")]
    run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
        "-nodes", "-keyout", str(ca_key), "-out", str(ca), "-days", "1", "-subj",
        "/CN=Synthetic independent history CA", "-addext", "basicConstraints=critical,CA:TRUE")
    run("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
        "-nodes", "-keyout", str(key), "-out", str(csr), "-subj", "/CN=Synthetic history")
    ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                   "extendedKeyUsage=serverAuth\nsubjectAltName=DNS:history.ciq.example\n")
    run("openssl", "x509", "-req", "-in", str(csr), "-CA", str(ca), "-CAkey", str(ca_key),
        "-set_serial", "1", "-days", "1", "-extfile", str(ext), "-out", str(cert))
    key.chmod(0o600)
    ca_key.chmod(0o600)
    prefix = "/tmp/ciq-history-tls-" + uuid4().hex
    remote_cert, remote_key = prefix + ".pem", prefix + ".key"
    root = create_engine(EXPECTED, isolation_level="AUTOCOMMIT")
    original = {}
    hba = "/var/lib/postgresql/data/pg_hba.conf"
    original_hba = run("docker", "exec", identifier, "cat", hba)
    restricted = []

    def replace_hba(raw):
        fixture_file(identifier, hba, raw)
        run("docker", "exec", "--user", "0", identifier, "chown", "postgres:postgres", hba)
        with root.connect() as db:
            db.scalar(text("SELECT pg_reload_conf()"))
        time.sleep(0.1)  # Fixture-only bounded reload handoff; no application retry.

    def require_tls(role):
        assert role.startswith(("ciq_history_", "ciq_host_")) and role.isidentifier()
        restricted.append(role)
        prefix = "".join("hostnossl all " + value + " 0.0.0.0/0 reject\n"
                         for value in restricted).encode()
        replace_hba(prefix + original_hba)

    def settings(values):
        with root.connect() as db:
            raw = db.connection.driver_connection
            for name, value in values.items():
                raw.execute(sql.SQL("ALTER SYSTEM SET {} TO {}").format(
                    sql.Identifier(name), sql.Literal(value)))
            raw.execute("SELECT pg_reload_conf()")
        for _ in range(30):
            with root.connect() as db:
                if db.scalar(text("SHOW ssl")) == values["ssl"]:
                    return
            time.sleep(0.1)
        pytest.fail("Disposable TLS reload timed out")

    try:
        fixture_file(identifier, remote_cert, cert.read_bytes())
        fixture_file(identifier, remote_key, key.read_bytes())
        run("docker", "exec", "--user", "0", identifier,
            "chown", "postgres:postgres", remote_cert, remote_key)
        run("docker", "exec", "--user", "0", identifier, "chmod", "600", remote_key)
        with root.connect() as db:
            assert db.scalar(text("SHOW server_version_num"))[:2] == "17"
            original = {name: db.scalar(text("SHOW " + name))
                        for name in ("ssl", "ssl_cert_file", "ssl_key_file")}
        settings({"ssl": "on", "ssl_cert_file": remote_cert, "ssl_key_file": remote_key})
        yield SimpleNamespace(ca=ca.read_bytes(), root=root, settings=settings,
                              require_tls=require_tls)
    finally:
        try:
            if original:
                replace_hba(original_hba)
                settings(original)
        finally:
            root.dispose()
            run("docker", "exec", "--user", "0", identifier,
                "rm", "-f", remote_cert, remote_key)


@pytest.fixture
def connected(tls, store):
    s = store
    for role in s.roles.values():
        tls.require_tls(role)
    with s.admin.begin() as db:
        raw = db.connection.driver_connection
        raw.execute(sql.SQL(PACKAGE.read_text()).format(
            owner=sql.Identifier(s.owner), history=sql.Identifier("ciq_agent_history")))
        for role in s.roles.values():
            raw.execute(sql.SQL("GRANT EXECUTE ON FUNCTION "
                "ciq_agent_history.connection(uuid,text,text) TO {}").format(sql.Identifier(role)))
        db_oid = raw.execute("SELECT oid FROM pg_database "
                             "WHERE datname=current_database()").fetchone()[0]
        login_oid = raw.execute("SELECT oid FROM pg_roles WHERE rolname=%s",
                               (s.roles["writer"],)).fetchone()[0]
    p = m.HistoryConnectionProfile("history.ciq.example", "127.0.0.1", 5432,
        s.database, db_oid, s.roles["writer"], login_oid, s.store_id, "writer",
        hashlib.sha256(tls.ca).hexdigest())
    owned = []
    def prepare(profile=p, ca=tls.ca, password=None):
        value = m.AuthenticatedHistoryEngine.prepare(profile, ca_pem=ca,
            password=password or s.engines["writer"].url.password)
        owned.append(value)
        return value
    try:
        yield SimpleNamespace(s=s, tls=tls, profile=p, prepare=prepare)
    finally:
        for engine in reversed(owned):
            engine.close()


def denied(engine):
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"), engine.begin():
        pytest.fail("Unverified connection escaped")
    assert engine._closed


def test_real_tls_scram_each_transaction_new_backend_and_original_sealed_ca(connected):
    s = connected
    engine = s.prepare()
    assert fcntl.fcntl(engine._ca, fcntl.F_GET_SEALS) & fcntl.F_SEAL_WRITE
    with pytest.raises(OSError):
        os.pwrite(engine._ca, b"X", 0)
    pids = []
    for _ in range(2):
        with engine.begin() as db:
            pids.append(db.scalar(text("SELECT pg_backend_pid()")))
            assert db.scalar(text("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()"))
            assert db.scalar(text("SHOW statement_timeout")) == "1s"
            assert db.scalar(text("SHOW lock_timeout")) == "1s"
            assert db.scalar(text("SHOW idle_in_transaction_session_timeout")) == "2s"
            assert db.scalar(text("SHOW synchronous_commit")) == "on"
            assert db.scalar(text("SHOW search_path")) in {"", '""'}
    assert pids[0] != pids[1]
    s.s.engines["writer"].dispose()  # The authenticated engine performs the actual append.
    from ciq_api.agent_single_call_history_store import append_single_call_history
    append_single_call_history(engine, s.s.pin, store_id=s.s.store_id,
        record=s.s.records[0], previous_sha256=None)
    fence(s.s)


@pytest.mark.parametrize("changes", [
    {"hostname": "wrong.ciq.example"}, {"store_id": uuid4()},
    {"database_oid": 1}, {"login_oid": 1}, {"channel": "recovery"},
])
def test_actual_wrong_tls_or_enrolled_identity_denies_before_product_access(connected, changes):
    denied(connected.prepare(replace(connected.profile, **changes)))


def test_actual_bad_password_has_no_fallback_or_retry(connected):
    denied(connected.prepare(password="DUMMY-wrong-password-123456"))


def test_actual_untrusted_ca_never_authenticates(connected):
    # A real, unrelated public CA has a valid PEM encoding but no server trust.
    other = Path("/etc/ssl/certs/ISRG_Root_X1.pem").read_bytes()
    p = replace(connected.profile, ca_sha256=hashlib.sha256(other).hexdigest())
    denied(connected.prepare(p, ca=other))


@pytest.mark.parametrize("mutation", ["principal", "installation", "role", "membership", "grant"])
def test_existing_owner_rechecks_revocation_on_next_physical_connection(connected, mutation):
    s = connected.s
    engine = connected.prepare()
    with engine.begin() as db:
        assert db.scalar(text("SELECT 1")) == 1
    with s.admin.begin() as db:
        raw = db.connection.driver_connection
        if mutation == "principal":
            raw.execute("UPDATE ciq_agent_history.principal "
                        "SET enabled=false WHERE channel='writer'")
        elif mutation == "installation":
            raw.execute("UPDATE ciq_agent_history.installation SET enabled=false")
        elif mutation == "role":
            raw.execute(sql.SQL("ALTER ROLE {} INHERIT").format(sql.Identifier(s.roles["writer"])))
        elif mutation == "membership":
            raw.execute(sql.SQL("GRANT {} TO {}").format(
                sql.Identifier(s.roles["writer"]), sql.Identifier(s.roles["recovery"])))
        else:
            raw.execute(sql.SQL("REVOKE EXECUTE ON FUNCTION "
                "ciq_agent_history.connection(uuid,text,text) FROM {}").format(
                    sql.Identifier(s.roles["writer"])))
    denied(engine)


def test_actual_disabled_tls_refused(connected):
    try:
        connected.tls.settings({"ssl": "off"})
        denied(connected.prepare())
    finally:
        connected.tls.settings({"ssl": "on"})


def test_actual_statement_deadline_fences_owner(connected):
    engine = connected.prepare()
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"), engine.begin() as db:
        db.execute(text("SELECT pg_sleep(4)"))
    denied(engine)


def test_server_login_policy_denies_plaintext_even_with_enrollment_execute_grant(connected):
    s = connected.s
    from sqlalchemy.exc import DBAPIError
    clear = create_engine(s.engines["writer"].url, connect_args={"sslmode": "disable"})
    try:
        with pytest.raises(DBAPIError), clear.begin() as db:
            db.execute(text("SELECT ciq_agent_history.connection(:store,'writer',:nonce)"),
                       {"store": s.store_id, "nonce": "a"*64})
    finally:
        clear.dispose()


def test_connection_identity_alone_does_not_enable_consent_or_dispatch(connected):
    # Enrolled connector can authenticate before a record/consent exists.
    # It never writes history, claims authority or creates a provider attempt.
    s = connected.s
    with connected.prepare().begin() as db:
        assert db.scalar(text("SELECT 1")) == 1
    with s.admin.begin() as db:
        assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.record")) == 0
        assert db.scalar(text("SELECT sequence FROM ciq_agent_history.attempt")) == 0
    append(s, 0)


def test_actual_authority_lifecycle_through_authenticated_host_connection(tls, authority):
    s = authority
    tls.require_tls(s.host_role)
    with s.admin.begin() as db:
        raw = db.connection.driver_connection
        raw.execute(sql.SQL(PACKAGE.read_text()).format(
            owner=sql.Identifier(s.owner), history=sql.Identifier("ciq_agent_history")))
        raw.execute(sql.SQL("GRANT EXECUTE ON FUNCTION "
            "ciq_agent_history.connection(uuid,text,text) TO {}").format(
                sql.Identifier(s.host_role)))
        db_oid = raw.execute("SELECT oid FROM pg_database "
                             "WHERE datname=current_database()").fetchone()[0]
        login_oid = raw.execute("SELECT oid FROM pg_roles WHERE rolname=%s",
                               (s.host_role,)).fetchone()[0]
    p = m.HistoryConnectionProfile("history.ciq.example", "127.0.0.1", 5432,
        s.database, db_oid, s.host_role, login_oid, s.store_id, "host",
        hashlib.sha256(tls.ca).hexdigest())
    engine = m.AuthenticatedHistoryEngine.prepare(p, ca_pem=tls.ca,
        password=s.host_engine.url.password)
    try:
        append(s, 0)
        enable(s)
        from ciq_api.agent_single_call_authority import ClaimedSingleCallAuthority
        claim = ClaimedSingleCallAuthority.claim(engine, s.pin, store_id=s.store_id,
                                                 platform=s.platform)
        try:
            assert claim.admit(s.pin) == "fresh"
        finally:
            assert claim.close()
        assert claim.admit(s.pin) == "denied"
    finally:
        engine.close()


@pytest.mark.parametrize("remaining,offset", [(90, 0), (90, 1), (None, 0), (600, 0), (20, 0)])
def test_server_verified_exact_password_expiry_without_role_management(
    connected, remaining, offset
):
    c = connected
    expires = int(time.time()) + (remaining or 90)
    package = PACKAGE.with_name("credential-lease.sql")
    with c.s.admin.begin() as db:
        raw = db.connection.driver_connection
        raw.execute(
            sql.SQL(package.read_text()).format(
                owner=sql.Identifier(c.s.owner), history=sql.Identifier("ciq_agent_history")
            )
        )
        raw.execute(
            sql.SQL(
                "GRANT EXECUTE ON FUNCTION "
                "ciq_agent_history.credential_lease(uuid,text,text,bigint) TO {}"
            ).format(sql.Identifier(c.profile.login_name))
        )
    with c.tls.root.begin() as db:
        raw = db.connection.driver_connection
        raw.execute(
            sql.SQL("ALTER ROLE {} VALID UNTIL {}").format(
                sql.Identifier(c.profile.login_name),
                sql.Literal(
                    "infinity" if remaining is None
                    else datetime.fromtimestamp(expires, UTC).isoformat()
                ),
            )
        )
    engine = c.prepare()
    try:
        if remaining == 90 and offset == 0:
            with engine.begin() as db:
                answer = db.scalar(
                    text("SELECT ciq_agent_history.credential_lease(:s,:c,:n,:e)"),
                    dict(s=c.s.store_id, c="writer", n="a" * 64, e=expires),
                )
                assert answer == {
                    "protocol": "single-call-history-credential-lease-v1",
                    "store_id": str(c.s.store_id),
                    "channel": "writer",
                    "nonce": "a" * 64,
                    "database_oid": c.profile.database_oid,
                    "database_name": c.profile.database_name,
                    "login_oid": c.profile.login_oid,
                    "login_name": c.profile.login_name,
                    "activation": "disabled",
                    "dispatch_allowed": False,
                    "expires_at": expires,
                }
        else:
            with pytest.raises(ValueError), engine.begin() as db:
                db.scalar(
                    text("SELECT ciq_agent_history.credential_lease(:s,:c,:n,:e)"),
                    dict(s=c.s.store_id, c="writer", n="a" * 64, e=expires + offset),
                )
    finally:
        # Test-only administrator restores this disposable fixture login.
        with c.tls.root.begin() as db:
            db.connection.driver_connection.execute(
                sql.SQL("ALTER ROLE {} VALID UNTIL 'infinity'").format(
                    sql.Identifier(c.profile.login_name)
                )
            )
