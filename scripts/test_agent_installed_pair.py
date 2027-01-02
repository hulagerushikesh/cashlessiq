"""Run the verified installed entries under separate PID 1 units in disposable CI."""

import copy
import hashlib
import json
import os
import re
import select
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import ExitStack, contextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import sleep, time
from urllib.parse import quote, urlencode
from uuid import uuid4

from scripts.agent_test_anthropic_access import (
    ACCESS,
    EXCHANGE_EVENTS,
    PASS,
    REFUSALS,
    metadata_server,
    reply_to_exchange,
)
from scripts.agent_test_pair_units import (
    ETC,
    INSTALL,
    JOURNAL,
    RUN,
    RUNTIME_PYTHON,
    SOCKET,
    assert_retired,
    feed,
    finished,
    fixture_identities,
    retained_journal,
    run,
    state,
    successful_retirement,
    systemctl,
    unit,
    wait_for,
    write,
)
from scripts.gcs_write_limit import REFUSAL, configured_limit
from scripts.test_agent_receipt_peer import docker, interrupted
from scripts.test_agent_single_call_cgroup import guard, prepare_controllers
from scripts.test_agent_single_call_runtime import mount, unmount
from scripts.verify_agent_acceptance_artifacts import (
    ANTHROPIC_PASS,
    FAST_START_FIX,
    RESERVATION_FIX,
    SOURCE_CLOSE_FIX,
    fixture_release,
)

ROOT = Path(__file__).resolve().parents[1]
ROLES = ("writer", "recovery", "host")
DATABASE = "ciq_offline_pair"
PG = "postgres:17-bookworm"
PG_HOME = "/var/lib/postgresql/data"
HISTORY_PORT = 5433
ANTHROPIC = os.environ.get("CIQ_AGENT_PAIR_PROVIDER") == "anthropic"
PROVIDER_HOST = "api.anthropic.com" if ANTHROPIC else "reviewed-account.snowflakecomputing.com"
PROVIDER_ADDRESS = "1.1.1.1"
PROVIDER_TOKEN = "DUMMY-installed-pair-provider"
IAM_HOST = "iamcredentials.googleapis.com"
GCS_HOST = "storage.googleapis.com"
PG_HOST = "history.ciq.example"
ACCOUNT = "ciq-offline-only@cashlessiq-dev-rush.iam.gserviceaccount.com"
DELEGATION = "DUMMY-offline-delegation-token"
WITNESS_TOKEN = "DUMMY-offline-witness-token"
PINS = fixture_release()
RESERVING = (RESERVATION_FIX, FAST_START_FIX, ANTHROPIC_PASS)


def sql(identifier, command, *, database=DATABASE, port=HISTORY_PORT):
    result = subprocess.run(
        (
            "docker",
            "exec",
            "-i",
            "-u",
            "postgres",
            identifier,
            "psql",
            "-X",
            "-Aqt",
            "-v",
            "ON_ERROR_STOP=1",
            "-p",
            str(port),
            "-d",
            database,
        ),
        input=command.encode(),
        capture_output=True,
        timeout=12,
    )
    if result.returncode:
        raise RuntimeError("Disposable pair PostgreSQL setup/query failed")
    return result.stdout.decode().strip()


@contextmanager
def postgres(peer=None, *, clinical=False):
    docker("pull", PG, timeout=100)
    port = 5432 if peer or clinical else HISTORY_PORT
    network = "container:" + peer if peer else "none"
    identifier = (
        docker(
            "create",
            "--name",
            "ciq-installed-pair-" + uuid4().hex,
            "--network",
            network,
            "--read-only",
            "--memory",
            "512m",
            "--memory-swap",
            "512m",
            "--cpus",
            "1",
            "--pids-limit",
            "64",
            "--cap-drop",
            "ALL",
            *(
                v
                for cap in ("SETUID", "SETGID", "CHOWN", "DAC_OVERRIDE", "FOWNER")
                for v in ("--cap-add", cap)
            ),
            "--security-opt",
            "no-new-privileges",
            "--tmpfs",
            PG_HOME + ":rw,nosuid,nodev,noexec,size=192m,mode=755",
            "--tmpfs",
            "/var/run/postgresql:rw,nosuid,nodev,noexec,size=4m,mode=777",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
            "--env",
            "POSTGRES_PASSWORD="
            + (
                "ciq-disposable-agent-ledger"
                if peer or clinical
                else "ciq-unused-local-pair-superuser-password"
            ),
            "--env",
            "POSTGRES_INITDB_ARGS=--auth-local=trust --auth-host=scram-sha-256",
            PG,
            "-c",
            "listen_addresses=127.0.0.1",
            "-c",
            f"port={port}",
            "-c",
            "log_connections=on",
            "-c",
            "shared_buffers=16MB",
        )
        .stdout.decode()
        .strip()
    )
    try:
        assert len(identifier) == 64 and all(c in "0123456789abcdef" for c in identifier)
        config = json.loads(docker("inspect", identifier).stdout)[0]
        host = config["HostConfig"]
        assert host["NetworkMode"] == network and not host["PortBindings"] and not host["Binds"]
        assert host["ReadonlyRootfs"] and not host["Privileged"]
        assert all(item["Type"] == "tmpfs" for item in config["Mounts"])
        docker("start", identifier)

        def ready():
            return (
                docker("exec", identifier, "cat", "/proc/1/comm", check=False).stdout
                == b"postgres\n"
                and docker(
                    "exec", identifier, "pg_isready", "-U", "postgres", "-p", str(port), check=False
                ).returncode
                == 0
            )

        wait_for(ready, "Disposable pair database readiness timed out", seconds=30)
        info = json.loads(docker("inspect", identifier).stdout)[0]["State"]
        assert info["Running"] and not info["OOMKilled"] and info["Pid"] > 1
        yield identifier, Path(f"/proc/{info['Pid']}/ns/net")
    finally:
        docker("rm", "-f", identifier)
        assert not docker("ps", "-aq", "--no-trunc", "--filter", "id=" + identifier).stdout
        print("PASS: paired-launcher PostgreSQL container retired", flush=True)


def certificates(directory):
    ca, ca_key = directory / "ca.pem", directory / "ca.key"
    leaf, key, csr, extensions = (
        directory / name for name in ("leaf.pem", "leaf.key", "leaf.csr", "extensions")
    )
    run(
        "openssl",
        "req",
        "-x509",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:P-256",
        "-nodes",
        "-keyout",
        str(ca_key),
        "-out",
        str(ca),
        "-days",
        "1",
        "-subj",
        "/CN=CashlessIQ disposable pair CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
    )
    run(
        "openssl",
        "req",
        "-new",
        "-newkey",
        "ec",
        "-pkeyopt",
        "ec_paramgen_curve:P-256",
        "-nodes",
        "-keyout",
        str(key),
        "-out",
        str(csr),
        "-subj",
        "/CN=" + PG_HOST,
    )
    extensions.write_text(
        "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
        "extendedKeyUsage=serverAuth\nsubjectAltName="
        + ",".join("DNS:" + h for h in (PG_HOST, IAM_HOST, GCS_HOST, PROVIDER_HOST))
        + "\n"
    )
    run(
        "openssl",
        "x509",
        "-req",
        "-in",
        str(csr),
        "-CA",
        str(ca),
        "-CAkey",
        str(ca_key),
        "-set_serial",
        "1",
        "-days",
        "1",
        "-extfile",
        str(extensions),
        "-out",
        str(leaf),
    )
    ca_key.unlink()
    return ca.read_text(), leaf, key


def setup_database(identifier, leaf, key, *, enrolled=False):
    prefix = "ciq_history_" if enrolled else "ciq_pair_"
    enabled = "false" if enrolled else "true"
    for local, name in ((leaf, "fixture.pem"), (key, "fixture.key")):
        run(
            "docker",
            "exec",
            "-i",
            "-u",
            "postgres",
            identifier,
            "sh",
            "-c",
            'umask 077; exec tee "$1" >/dev/null',
            "ciq-fixture",
            PG_HOME + "/" + name,
            input=local.read_bytes(),
        )
    for setting, value in (
        ("ssl_cert_file", "fixture.pem"),
        ("ssl_key_file", "fixture.key"),
        ("ssl", "on"),
    ):
        sql(identifier, f"ALTER SYSTEM SET {setting}='{value}';", database="postgres")
    sql(identifier, "SELECT pg_reload_conf();", database="postgres")
    wait_for(
        lambda: sql(identifier, "SHOW ssl;", database="postgres") == "on",
        "Disposable pair PostgreSQL TLS reload failed",
    )
    sql(identifier, f"CREATE DATABASE {DATABASE};", database="postgres")
    store = str(uuid4())
    from scripts.package_agent_review import committed_files

    source = committed_files(PINS.revision)
    for name in ("history", "authority", "witness", "connection", "credential-lease"):
        sql(
            identifier,
            source[f"deploy/agent-history/{name}.sql"]
            .decode()
            .format(history="ciq_agent_history", owner="ciq_pair_history_owner"),
        )
    sql(
        identifier,
        f"""
        REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC;
        REVOKE ALL ON SCHEMA public FROM PUBLIC;
        INSERT INTO ciq_agent_history.installation SELECT 1,oid,datname,'{store}',{enabled}
          FROM pg_database WHERE datname=current_database();
        """,
    )
    for role in ROLES:
        login = prefix + role
        sql(
            identifier,
            f"""
            CREATE ROLE {login} NOLOGIN NOINHERIT VALID UNTIL '-infinity';
            GRANT CONNECT ON DATABASE {DATABASE} TO {login};
            GRANT USAGE ON SCHEMA ciq_agent_history TO {login};
            GRANT EXECUTE ON FUNCTION ciq_agent_history.connection(uuid,text,text),
              ciq_agent_history.credential_lease(uuid,text,text,bigint),
              ciq_agent_history.checkpoint_open(text,uuid,text,bigint,text),
              ciq_agent_history.checkpoint_close(text,uuid,text,bigint,text,text) TO {login};
            INSERT INTO ciq_agent_history.principal SELECT '{role}',oid,rolname,{enabled}
              FROM pg_roles WHERE rolname='{login}';
            """,
        )
    sql(
        identifier,
        f"""
        GRANT EXECUTE ON FUNCTION ciq_agent_history.host(text,uuid,text,text,text) TO {prefix}host;
        GRANT EXECUTE ON FUNCTION ciq_agent_history.append(text,uuid,text,text) TO {prefix}writer;
        GRANT EXECUTE ON FUNCTION ciq_agent_history.fence(text,uuid),
          ciq_agent_history.latest(text,uuid) TO {prefix}recovery;
        """,
    )
    hba = (
        f"local all postgres trust\n"
        f"hostssl {DATABASE} {prefix}writer,{prefix}recovery,{prefix}host "
        "127.0.0.1/32 scram-sha-256\n"
        "host all all 0.0.0.0/0 reject\nhost all all ::0/0 reject\n"
    )
    run(
        "docker",
        "exec",
        "-i",
        "-u",
        "postgres",
        identifier,
        "sh",
        "-c",
        'exec tee "$1" >/dev/null',
        "ciq-fixture",
        PG_HOME + "/pg_hba.conf",
        input=hba.encode(),
    )
    sql(identifier, "SELECT pg_reload_conf();", database="postgres")
    assert sql(identifier, "SELECT count(*) FROM pg_hba_file_rules WHERE error IS NOT NULL;") == "0"
    return store


def fixture_checkpoint(identifier, pin, witness, public_record="DUMMY-public-ready-record"):
    from ciq_api.agent_contracts import canonical_json
    from ciq_api.agent_history_witness import WitnessHead

    epoch = "b" * 64
    digest = hashlib.sha256(public_record.encode()).hexdigest()
    operation, raw = pin.operation_id, pin.canonical()
    state = json.loads(
        sql(
            identifier,
            f"""
        BEGIN;
        INSERT INTO ciq_agent_history.attempt
          VALUES ('{operation}', $pin${raw}$pin$, true, false, 1, '{digest}');
        INSERT INTO ciq_agent_history.record
          VALUES ('{operation}', 1, $record${public_record}$record$, '{digest}');
        INSERT INTO ciq_agent_history.consent VALUES ('{operation}', true);
        INSERT INTO ciq_agent_history.checkpoint(operation_id,epoch)
          VALUES ('{operation}','{epoch}');
        COMMIT;
        SELECT ciq_agent_history._checkpoint_state($pin${raw}$pin$,'{witness.store_id}');
        """,
        )
    )
    head = WitnessHead(witness.store_id, witness.pin_sha256, 0, epoch, state["state_sha256"])
    return digest, {
        "bucket": witness.bucket,
        "name": witness.key,
        "generation": "1",
        "metageneration": "1",
        "cacheControl": "no-store",
        "metadata": {"checkpoint": canonical_json(head.document())},
    }


def fake_services(
    leaf, key, events, expected, *, keep_alive=False, request_delay=0, write_limit=None
):
    assert 0 <= request_delay <= 0.2
    # Never silently unlimited: the accepted allowance is stated in the job log.
    limit = configured_limit() if write_limit is None else write_limit
    print(f"PASS: synthetic storage allows a burst of {limit.burst or 'unlimited'} "
          "same-name writes, then one per second", flush=True)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1" if keep_alive else "HTTP/1.0"

        def setup(self):
            super().setup()
            if keep_alive:
                self.request.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def log_message(self, *args):
            pass

        def do_POST(self):
            if request_delay:
                sleep(request_delay)
            length = int(self.headers.get("Content-Length", "0"))
            if self.headers.get("Host") == GCS_HOST:
                self.update_witness(length)
                return
            path = "/v1/projects/-/serviceAccounts/" + quote(ACCOUNT, safe="")
            if (
                self.headers.get("Host") == IAM_HOST
                and self.path == path + ":generateAccessToken"
                and self.headers.get("Authorization") == "Bearer " + DELEGATION
                and 0 < length < 1024
                and json.loads(self.rfile.read(length))
                == {
                    "scope": ["https://www.googleapis.com/auth/devstorage.read_write"],
                    "lifetime": "120s",
                }
            ):
                events.append("iam")
                expiry = datetime.now(UTC) + timedelta(seconds=119)
                self.reply(
                    200,
                    {
                        "accessToken": WITNESS_TOKEN,
                        "expireTime": expiry.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    },
                )
            else:
                events.append("unexpected-post")
                self.reply(400, {})

        def update_witness(self, length):
            from ciq_api.agent_history_gcs_witness import FIELDS
            from ciq_api.agent_history_witness import WitnessHead

            saved = expected["checkpoint"]
            mime = self.headers.get("Content-Type", "")
            if not (
                saved
                and 0 < length < 8192
                and mime.startswith("multipart/related; boundary=")
                and self.headers.get("Authorization") == "Bearer " + WITNESS_TOKEN
            ):
                events.append("unexpected-witness-update")
                self.reply(400, {})
                return
            if not limit.admit(saved["name"]):
                self.rfile.read(length)  # Keep the refused connection well formed.
                events.append("witness-throttled")
                print(f"FAIL: synthetic storage refused a same-name write with 429 after "
                      f"accepting {limit.accepted}", flush=True)
                self.reply(429, REFUSAL)
                return
            path = f"/upload/storage/v1/b/{saved['bucket']}/o?" + urlencode(
                {
                    "uploadType": "multipart",
                    "ifGenerationMatch": saved["generation"],
                    "ifMetagenerationMatch": saved["metageneration"],
                    "fields": FIELDS,
                }
            )
            if self.path != path:
                events.append("wrong-witness-precondition")
                self.reply(412, {})
                return
            message = BytesParser(policy=policy.default).parsebytes(
                (f"Content-Type: {mime}\r\n\r\n").encode() + self.rfile.read(length)
            )
            metadata, body = list(message.iter_parts())
            replacement = json.loads(metadata.get_payload(decode=True))
            checkpoint = replacement["metadata"]["checkpoint"]
            head = WitnessHead.parse(json.loads(checkpoint))
            before = WitnessHead.parse(json.loads(saved["metadata"]["checkpoint"]))
            assert not body.get_payload(decode=True)
            assert replacement == {
                "name": saved["name"],
                "cacheControl": "no-store",
                "metadata": {"checkpoint": checkpoint},
            }
            assert (head.pin_sha256, head.store_id) == (before.pin_sha256, before.store_id)
            # A held reservation may record progress or settle several committed
            # steps later. Earlier pinned releases settle after exactly one.
            advanced = head.sequence - before.sequence
            marked = before.status == head.status == "pending"
            if head.status == "denied":
                assert before.status in {"ready", "pending"} and advanced == 0
            elif before.status == "ready":
                assert head.status == "pending" and advanced == 0
            else:
                assert before.status == "pending" and advanced >= 1
                assert head.epoch != before.epoch
                assert not marked or head.reservation == before.reservation
            saved["metadata"] = replacement["metadata"]
            saved["generation"] = str(int(saved["generation"]) + 1)
            events.append("witness-marked" if marked else "witness-" + head.status)
            fault = expected.get("fault")
            if (
                fault
                and not expected.get("fault_fired")
                and before.status == "pending"
                and head.status != "denied"
                and expected["record_count"]() == {"issue-ack": 2, "observe-ack": 3}[fault]
            ):
                # SQL and the CAS have committed. Lose exactly this response;
                # no code substitution or second POST can resolve the ambiguity.
                expected["fault_fired"] = True
                events.append(fault + "-lost")
                self.close_connection = True
                return
            self.reply(200, saved)

        def do_GET(self):
            if request_delay:
                sleep(request_delay)
            if (
                self.headers.get("Host") == GCS_HOST
                and self.path == expected["object"]
                and self.headers.get("Authorization") == "Bearer " + WITNESS_TOKEN
            ):
                if expected["checkpoint"] is None:
                    events.append("witness-missing")
                    self.reply(404, {})
                else:
                    events.append("witness-read")
                    self.reply(200, expected["checkpoint"])
            else:
                events.append("unexpected-get")
                self.reply(400, {})

        def reply(self, code, doc):
            data = json.dumps(doc).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(leaf, key)
    server = HTTPServer(("127.0.0.1", 443), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    server.socket.settimeout(2)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    return server, thread


@contextmanager
def history_observer(identifier):
    process = subprocess.Popen(
        (
            "docker",
            "exec",
            "-i",
            "-u",
            "postgres",
            identifier,
            "psql",
            "-XAtq",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            DATABASE,
            "-p",
            str(HISTORY_PORT),
        ),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:

        def record_count():
            process.stdin.write(b"SELECT count(*) FROM ciq_agent_history.record;\n")
            process.stdin.flush()
            assert select.select([process.stdout], [], [], 2)[0]
            value = process.stdout.readline().strip()
            assert value in {b"0", b"1", b"2", b"3"}
            return int(value)

        assert record_count() == 0
        yield record_count
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        process.stdout.close()
        assert process.returncode == 0


@contextmanager
def clinical_fixture(directory):
    if os.environ.get("CIQ_AGENT_STAGED_CLINICAL") == "1":
        from scripts.agent_test_clinical import prepare
        from scripts.package_agent_review import committed_files

        source = directory / "reviewed"
        for name, value in committed_files(PINS.revision).items():
            if name.startswith("apps/api/migrations/") or name in {
                "deploy/agent-controller/scope-capture.sql",
                "deploy/agent-controller/single-call.sql",
            }:
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                write(path, value)
        identity, options = "f" * 64, {}
        if ANTHROPIC:
            from ciq_api.agent_anthropic_pass import AnthropicAccess
            from ciq_api.agent_installed_operator import access_sha256

            identity, options = access_sha256(AnthropicAccess(**ACCESS)), {"anthropic": True}
        with prepare(
            source, approval_sha256="a" * 64, provider_sha256=identity, **options
        ) as material:
            yield material
        return
    assert not ANTHROPIC, "The Anthropic rehearsal needs the staged clinical operator"
    target = directory / "clinical.json"
    python = ROOT / "apps/api/.venv/bin/python"
    assert python.is_file()
    env = {
        **os.environ,
        "CIQ_AGENT_CONTROLLER_TEST": "1",
        "TEST_DATABASE_URL": "postgresql+psycopg://postgres:"
        "ciq-disposable-agent-ledger@127.0.0.1:5432/postgres",
    }
    with (directory / "clinical-stderr").open("xb") as diagnostics:
        process = subprocess.Popen(
            (
                str(python),
                "-B",
                "-m",
                "scripts.prepare_agent_pair_clinical",
                str(target),
                str(directory),
            ),
            cwd=ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=diagnostics,
        )
        try:

            def prepared():
                if process.poll() is not None:
                    raise RuntimeError("Synthetic clinical setup failed")
                return target.is_file() and target.stat().st_size > 0

            wait_for(prepared, "Synthetic clinical setup timed out", seconds=45)
            # The helper closes the file immediately after writing this JSON.
            material = json.loads(target.read_bytes())
            target.unlink()
            yield material
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
            if process.returncode:
                # Fixed coordinates only; the setup uses dummy credentials.
                text = (directory / "clinical-stderr").read_text(errors="replace")
                print(
                    "PUBLIC: clinical setup sites: "
                    + ",".join(
                        name + ":" + line
                        for name, line in re.findall(r"/([a-z_]+\.py)\", line ([0-9]+)", text)[-8:]
                    ),
                    flush=True,
                )
                raise RuntimeError("Synthetic clinical setup/retirement failed")


@contextmanager
def fixture_provider(leaf, key, material, events, history, clinical, control):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if ANTHROPIC and self.path == "/v1/oauth/token":
                reply_to_exchange(self, events, control)
                return
            length = int(self.headers.get("Content-Length", "0"))
            path, token, name, value = (
                ("/v1/messages", PASS, "anthropic-version", "2023-06-01")
                if ANTHROPIC
                else (
                    "/api/v2/cortex/agent:run",
                    PROVIDER_TOKEN,
                    "X-Snowflake-Authorization-Token-Type",
                    "PROGRAMMATIC_ACCESS_TOKEN",
                )
            )
            if (
                self.path != path
                or self.headers.get("Host") != PROVIDER_HOST
                or self.headers.get("Authorization") != "Bearer " + token
                or self.headers.get("x-api-key") is not None
                or self.headers.get(name) != value
                or not 0 < length <= 256000
                or self.rfile.read(length) != material["body"].encode()
            ):
                events.append("unexpected-provider")
                self.send_error(400)
                return
            # The original receipt/claim transaction must be committed before
            # even the synthetic endpoint sees a POST.
            assert sql(history, "SELECT count(*) FROM ciq_agent_history.host_claim;") == "1"
            assert sql(history, "SELECT count(*) FROM ciq_agent_history.record;") == "2"
            assert clinical_state(clinical, material) == "checkpointed|0"
            events.append("provider-post")
            response = material["response"].encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(leaf, key)
    context.set_servername_callback(
        lambda _sock, name, _ctx: events.append(
            "provider-tls" if name == PROVIDER_HOST else "unexpected-provider-tls"
        )
    )
    server = HTTPServer((PROVIDER_ADDRESS, 443), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()
        assert not thread.is_alive()


def clinical_state(identifier, material):
    return sql(
        identifier,
        "SELECT phase,(SELECT count(*) FROM ciq_agent_single_call.comparison) "
        "FROM ciq_agent_single_call.authorization;",
        database=material["custody"]["database"],
        port=5432,
    )


def scenario(
    mode,
    identifier,
    store,
    directory,
    namespace,
    hosts,
    ca,
    record,
    events,
    expected,
    *,
    diagnostic=False,
    material=None,
    ready_record=None,
    trust=None,
):
    from dataclasses import asdict
    from uuid import UUID

    from ciq_api.agent_history_connection import HistoryConnectionProfile
    from ciq_api.agent_history_credentials import enrollment_digest
    from ciq_api.agent_history_gcs_witness import FIELDS, GCSWitnessProfile
    from ciq_api.agent_single_call_journal import ReviewedCallPin

    from scripts.test_agent_acceptance_mount import synthetic_pin

    pin = (
        synthetic_pin()
        if material is None
        else ReviewedCallPin.model_validate_json(json.dumps(material["custody"]["pin"]))
    )
    pin_sha = hashlib.sha256(pin.canonical().encode()).hexdigest()
    sha = hashlib.sha256(ca.encode()).hexdigest()
    db_oid = int(sql(identifier, "SELECT oid FROM pg_database WHERE datname=current_database();"))
    expiry = int(time()) + 95
    passwords, profiles = [], []
    for role in ROLES:
        login = "ciq_pair_" + role
        password = "DUMMY-offline-" + uuid4().hex
        passwords.append(password)
        end = expiry - (10 if mode == "wrong-expiry" and role == "writer" else 0)
        valid_until = datetime.fromtimestamp(end, UTC).isoformat()
        sql(
            identifier,
            f"ALTER ROLE {login} LOGIN PASSWORD '{password}' VALID UNTIL '{valid_until}';",
        )
        oid = int(sql(identifier, f"SELECT oid FROM pg_roles WHERE rolname='{login}';"))
        profiles.append(
            HistoryConnectionProfile(
                PG_HOST,
                "127.0.0.1",
                HISTORY_PORT,
                DATABASE,
                db_oid,
                login,
                oid,
                UUID(store),
                role,
                sha,
            )
        )
    witness = GCSWitnessProfile("ciq-offline-pair-witness", UUID(store), pin_sha, sha)
    if mode in {"success", "issue-ack", "observe-ack"}:
        ready_digest, expected["checkpoint"] = fixture_checkpoint(
            identifier, pin, witness, ready_record.decode()
        )
    elif mode == "recovery":
        ready_digest = hashlib.sha256(ready_record).hexdigest()
    elif mode == "material-refused":
        ready_digest, expected["checkpoint"] = fixture_checkpoint(identifier, pin, witness)
    else:
        ready_digest, expected["checkpoint"] = "a" * 64, None
    expected["object"] = (
        f"/storage/v1/b/{witness.bucket}/o/{quote(witness.key, safe='')}?"
        + urlencode({"fields": FIELDS})
    )
    release = json.loads(record)
    runtime = {
        k: release[k] for k in ("revision", "wheel_manifest_sha256", "native_manifest_sha256")
    }
    doc = {
        "schema": "ciq-installed-enrollment-v1",
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "os_release_sha256": hashlib.sha256(Path("/usr/lib/os-release").read_bytes()).hexdigest(),
        "pin": json.loads(pin.canonical()),
        "history_profiles": [asdict(p) for p in profiles],
        "witness_profile": asdict(witness),
        "iam_profile": {"service_account": ACCOUNT, "ca_sha256": sha},
        "history_ca_pem": ca,
        "witness_ca_pem": ca,
        "iam_ca_pem": ca,
        "runtime": runtime | {"record_sha256": PINS.runtime},
        "ready_sha256": ready_digest,
    }
    payload = {
        "pin_sha256": pin_sha,
        "enrollment_sha256": enrollment_digest(tuple(profiles), witness),
        "credentials": {
            "expires_at": expiry,
            "passwords": passwords,
            "delegation_token": DELEGATION,
        },
        "material": {
            "custody": material["custody"] if material else {},
            **(
                {"anthropic_access": ACCESS}
                if ANTHROPIC and material
                else {
                    "provider_token": PROVIDER_TOKEN if material else "DUMMY-unused-provider-token"
                }
            ),
        },
    }
    source, coordinator = ["ciq-single-attempt-" + uuid4().hex + ".service" for _ in range(2)]
    fifo = directory / (mode + ".fifo")
    os.mkfifo(fifo, mode=0o600)
    paths = []
    trace_paths = [directory / (name + ".trace") for name in (source, coordinator)]
    offset = len(events)
    try:
        paths.append(
            unit(
                source,
                namespace,
                hosts,
                fifo,
                diagnostic=trace_paths[0] if diagnostic else None,
                trust=trust,
                opt_alias=trust.parent / "opt" if trust is not None else None,
            )
        )
        paths.append(
            unit(
                coordinator,
                namespace,
                hosts,
                diagnostic=trace_paths[1] if diagnostic else None,
                trust=trust,
                opt_alias=trust.parent / "opt" if trust is not None else None,
            )
        )
        systemctl("daemon-reload")
        systemctl("start", "--no-block", source)
        feed(fifo, json.dumps(payload).encode())
        fifo.unlink()
        wait_for(lambda: SOCKET.is_socket(), "Installed credential source did not open its socket")
        original = state(source)
        assert original["ActiveState"] == "active" and original["MainPID"] != "0"
        if ANTHROPIC and material is not None:
            # One fresh pass, fetched in full before the socket could open.
            assert events[offset:] == EXCHANGE_EVENTS, events[offset:]
        override = "1" * 32 if mode == "wrong-invocation" else original["InvocationID"]
        doc["operator"] = {"unit": source, "invocation_id": override}
        config = ETC / "single-call.json"
        write(config, json.dumps(doc, default=str).encode())
        offset = len(events)
        before = docker("logs", identifier).stderr
        systemctl("start", "--no-block", coordinator)
        if mode == "success":

            def active_invocation():
                value = state(coordinator)["InvocationID"]
                return value if re.fullmatch(r"[0-9a-f]{32}", value) and value != "0" * 32 else None

            invocation = wait_for(active_invocation, "Coordinator invocation missing")
            wait_for(
                lambda: successful_retirement(coordinator, invocation),
                "PID 1 did not confirm original coordinator success",
                seconds=45,
            )
        else:
            final = wait_for(
                lambda: finished(coordinator),
                "Installed coordinator did not retire",
                seconds=45 if material is not None else 8,
            )
            assert_retired(final, coordinator)
        if mode in {"material-refused", "success", "issue-ack", "observe-ack"}:
            wait_for(
                lambda: successful_retirement(source, original["InvocationID"]),
                "PID 1 did not confirm original source success",
            )
        else:
            assert_retired(
                wait_for(lambda: finished(source), "Installed source did not retire"), source
            )
        assert not SOCKET.exists()
        assert JOURNAL.exists() == (material is not None)
        tail = docker("logs", identifier).stderr[len(before) :]
        expected_events = {
            "missing-witness": ["iam", "witness-missing"],
            "material-refused": [
                "iam",
                *(
                    # Reserve, claim, confirm; confirm, retire, settle.
                    ["witness-read", "witness-pending", "witness-read",
                     "witness-read", "witness-ready"]
                    if PINS in RESERVING else
                    ["witness-read", "witness-pending", "witness-ready",
                     "witness-pending", "witness-ready"]
                    if PINS == SOURCE_CLOSE_FIX else
                    ["witness-read", "witness-pending", "witness-ready"] * 2
                ),
            ],
        }.get(mode, [])
        actual_events = events[offset:]
        if mode == "success":
            assert actual_events[0] == "iam"
            assert actual_events.count("provider-post") == actual_events.count("provider-tls") == 1
            assert not any(event.startswith("unexpected") for event in actual_events)
            history_events = [event for event in actual_events[1:] if event.startswith("witness-")]
            if PINS in RESERVING:
                # Four writes for a whole attempt, whatever its length: one
                # reservation, two durable receipts and the final settlement.
                assert history_events[:2] == ["witness-read", "witness-pending"]
                assert history_events[-1] == "witness-ready"
                assert [event for event in history_events if event != "witness-read"] == [
                    "witness-pending", "witness-marked", "witness-marked", "witness-ready"
                ], history_events
            elif PINS == SOURCE_CLOSE_FIX:
                assert history_events[0] == "witness-read"
                assert history_events[1:] == ["witness-pending", "witness-ready"] * (
                    (len(history_events) - 1) // 2
                )
            else:
                assert history_events == ["witness-read", "witness-pending", "witness-ready"] * (
                    len(history_events) // 3
                )
        elif mode == "recovery":
            assert actual_events == ["iam", "witness-read"]
        elif mode in {"issue-ack", "observe-ack"}:
            assert actual_events[0] == "iam" and expected["fault_fired"]
            assert actual_events.count(mode + "-lost") == 1
            assert actual_events.count("provider-post") == int(mode == "observe-ack")
            assert not any(event.startswith("unexpected") for event in actual_events)
        else:
            assert actual_events == expected_events, (
                f"{mode}: observed {events[offset:]}; enrolled SQL logins: "
                + ",".join(role for role in ROLES if f"user=ciq_pair_{role}".encode() in tail)
            )
        if mode == "wrong-expiry":
            assert b"single_call_history_credential_lease_unavailable" in tail
        if mode == "wrong-invocation":
            assert b"user=ciq_pair_" not in tail
        if mode == "material-refused":
            assert (
                sql(
                    identifier,
                    """
                SELECT a.fenced,c.sequence,c.opened_xid IS NULL FROM ciq_agent_history.attempt a
                  JOIN ciq_agent_history.host_claim h USING (operation_id)
                  JOIN ciq_agent_history.checkpoint c USING (operation_id);
                """,
                )
                == "t|2|t"
            )
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.record;") == "1"
        elif mode in {"success", "issue-ack", "observe-ack"}:
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.record;") == (
                "2" if mode == "issue-ack" else "3"
            )
            if mode == "success":
                assert sql(identifier, "SELECT fenced FROM ciq_agent_history.attempt;") == "t"
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.host_claim;") == "1"
        elif mode == "recovery":
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.record;") == (
                "2" if expected.get("fault") == "issue-ack" else "3"
            )
            assert sql(identifier, "SELECT fenced FROM ciq_agent_history.attempt;") == "t"
        else:
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.attempt;") == "0"
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.record;") == "0"
        if not diagnostic:
            print(
                f"PASS: original installed pair {mode}; both units and socket retired", flush=True
            )
    except BaseException:
        if material is not None:
            print(
                "PUBLIC: installed pair events: " + mode + ": " + str(Counter(events[offset:])),
                flush=True,
            )
            print(
                "PUBLIC: history records at refusal: "
                + sql(identifier, "SELECT count(*) FROM ciq_agent_history.record;"),
                flush=True,
            )
        raise
    finally:
        for name, path in zip((source, coordinator)[: len(paths)], paths, strict=True):
            run("/usr/bin/systemctl", "stop", name)
            assert not (Path("/sys/fs/cgroup/system.slice") / name).exists()
            subprocess.run(
                ("/usr/bin/systemctl", "reset-failed", name),
                capture_output=True,
                timeout=5,
                check=False,
            )
            path.unlink()
        systemctl("daemon-reload")
        (ETC / "single-call.json").unlink(missing_ok=True)
        fifo.unlink(missing_ok=True)
        if diagnostic:
            for role, path in zip(("source", "coordinator"), trace_paths, strict=True):
                if path.is_file():
                    print(
                        f"Diagnostic-only {role} exception coordinates:\n"
                        + "\n".join(path.read_text().splitlines()[-35:]),
                        flush=True,
                    )


def refused_passes(material, directory, namespace, hosts, trust, events, control):
    """Each refusal ends the source alone: no socket, no claim and no model call."""
    from ciq_api.agent_single_call_journal import ReviewedCallPin

    pin = ReviewedCallPin.model_validate_json(json.dumps(material["custody"]["pin"]))
    pin_sha = hashlib.sha256(pin.canonical().encode()).hexdigest()
    for name, (changed, settings, expected_events) in REFUSALS.items():
        payload = {
            "pin_sha256": pin_sha,
            "enrollment_sha256": "e" * 64,
            "credentials": {"expires_at": int(time()) + 95, "passwords": ["DUMMY"] * 3,
                            "delegation_token": DELEGATION},
            "material": {"custody": material["custody"], **changed},
        }
        source = "ciq-single-attempt-" + uuid4().hex + ".service"
        fifo = directory / (name + ".fifo")
        os.mkfifo(fifo, mode=0o600)
        offset, path = len(events), None
        control.clear()
        control.update(settings)
        try:
            path = unit(source, namespace, hosts, fifo, trust=trust,
                        opt_alias=trust.parent / "opt")
            systemctl("daemon-reload")
            systemctl("start", "--no-block", source)
            feed(fifo, json.dumps(payload).encode())
            final = wait_for(
                lambda unit_name=source: finished(unit_name),
                "Refused credential source did not retire",
            )
            assert_retired(final, source)
            assert not SOCKET.exists()
            assert events[offset:] == expected_events, (name, events[offset:])
        finally:
            control.clear()
            run("/usr/bin/systemctl", "stop", source)
            subprocess.run(("/usr/bin/systemctl", "reset-failed", source),
                           capture_output=True, timeout=5, check=False)
            if path is not None:
                path.unlink()
            systemctl("daemon-reload")
            fifo.unlink()
        print(f"PASS: installed source refused before any handoff: {name}", flush=True)


def full_journey(
    identifier, clinical, store, directory, namespace, hosts, ca, leaf, key, raw, events, expected
):
    from uuid import UUID

    from ciq_api.agent_history_gcs_witness import GCSHistoryWitness, GCSWitnessProfile
    from ciq_api.agent_history_witness import deny_history_witness
    from ciq_api.agent_single_call_history_files import capture_single_call_history
    from ciq_api.agent_single_call_journal import ReviewedCallPin
    from ciq_api.agent_single_call_recovery import assess_single_call_history

    assert not Path("/proc/net/route").read_text().splitlines()[1:]
    run("ip", "address", "add", PROVIDER_ADDRESS + "/32", "dev", "lo")
    control = {}
    try:
        route = json.loads(run("ip", "-j", "route", "get", PROVIDER_ADDRESS))[0]
        assert route.get("type") == "local" and route["dev"] == "lo"
        assert set(name for _, name in socket.if_nameindex()) == {"lo"}
        assert not Path("/proc/net/route").read_text().splitlines()[1:]
        # The reviewed standalone Python's default OpenSSL trust paths are
        # /etc/ssl/cert.pem and /etc/ssl/certs. Shadow /etc/ssl in just the two
        # service mount namespaces; never edit the runner's trust store.
        paths = ssl.get_default_verify_paths()
        assert paths.openssl_cafile == "/etc/ssl/cert.pem"
        assert paths.openssl_capath == "/etc/ssl/certs"
        trust = directory / "ssl"
        trust.mkdir(mode=0o755)
        trust.chmod(0o755)
        (trust / "certs").mkdir(mode=0o755)
        write(trust / "cert.pem", ca.encode(), 0o644)
        (trust / "cert.pem").chmod(0o644)
        with (
            clinical_fixture(directory) as material,
            fixture_identities(),
            metadata_server(events, control, run) if ANTHROPIC else nullcontext(),
        ):
            mode = os.environ.get("CIQ_AGENT_PAIR_FAULT", "success")
            assert mode in {"success", "issue-ack", "observe-ack"}
            pin = ReviewedCallPin.model_validate_json(json.dumps(material["custody"]["pin"]))
            assert pin.hostname == PROVIDER_HOST and pin.address_ipv4 == PROVIDER_ADDRESS
            database = material["custody"]["database"]
            product_schema = material["product_schema"]
            assert re.fullmatch(r"ciq_controller_[a-f0-9]{24}", database)
            assert re.fullmatch(r"test_[a-f0-9]{32}", product_schema)
            assert clinical_state(clinical, material) == "staged|0"
            backup = run(
                "docker",
                "exec",
                "-u",
                "postgres",
                clinical,
                "pg_dump",
                "-Fc",
                "-p",
                "5432",
                "-d",
                database,
                timeout=15,
            )
            assert backup.startswith(b"PGDMP") and len(backup) < 8_000_000
            with (
                retained_journal(pin) as (descriptor, initial),
                fixture_provider(leaf, key, material, events, identifier, clinical, control),
                history_observer(identifier) as record_count,
            ):
                if ANTHROPIC and mode == "success":
                    refused_passes(material, directory, namespace, hosts, trust, events, control)
                    assert "provider-post" not in events
                    assert clinical_state(clinical, material) == "staged|0"
                    assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.attempt;") == "0"
                if mode != "success":
                    expected.update(fault=mode, record_count=record_count)
                diagnostic = os.environ.get("CIQ_AGENT_PAIR_DIAGNOSTIC") == "1"
                scenario(
                    mode,
                    identifier,
                    store,
                    directory,
                    namespace,
                    hosts,
                    ca,
                    raw,
                    events,
                    expected,
                    material=material,
                    ready_record=initial.record,
                    trust=trust,
                    diagnostic=diagnostic,
                )
                if diagnostic:
                    raise RuntimeError(
                        "Diagnostic-only entry is not the original paired acceptance"
                    )
                assert clinical_state(clinical, material) == (
                    "published|1" if mode == "success" else "checkpointed|0"
                )
                for name, count in material["counts"].items():
                    assert name in {"mvp_event", "review_audit", "review_outbox", "analytics_event"}
                    assert sql(
                        clinical,
                        f'SELECT count(*) FROM "{product_schema}"."{name}";',
                        database=database,
                        port=5432,
                    ) == str(count)
                assert (
                    sql(
                        clinical,
                        f"SELECT version FROM {product_schema}.review_case "
                        "WHERE request_id='REQ-FAKE-0';",
                        database=database,
                        port=5432,
                    )
                    == "0"
                )
                observed = capture_single_call_history(descriptor, owner_uid=53003, pin=pin)
                remote_record = sql(
                    identifier,
                    "SELECT raw FROM ciq_agent_history.record ORDER BY sequence DESC LIMIT 1;",
                )
                assert remote_record == observed.record.decode().strip()
                observed_digest = hashlib.sha256(observed.record).hexdigest()
                assert (
                    sql(
                        identifier,
                        "SELECT sha256 FROM ciq_agent_history.record "
                        "ORDER BY sequence DESC LIMIT 1;",
                    )
                    == observed_digest
                )
                assert (
                    assess_single_call_history(
                        observed.image,
                        pin=pin,
                        retained=observed.record,
                        retained_sha256=observed_digest,
                    ).outcome
                    == "held"
                )
                rollback = assess_single_call_history(
                    initial.image,
                    pin=pin,
                    retained=observed.record,
                    retained_sha256=observed_digest,
                )
                assert rollback.outcome == "quarantined" and not rollback.dispatch_allowed
                print(
                    "PASS: installed receipt history matches independent final record; "
                    "ready rollback quarantined",
                    flush=True,
                )

                # Deny outside authority BEFORE restoring the disposable product
                # DB. All original cgroups are gone and the synthetic provider
                # remains isolated. The original history and diagnostic head stay.
                witness = GCSWitnessProfile(
                    "ciq-offline-pair-witness",
                    UUID(store),
                    hashlib.sha256(pin.canonical().encode()).hexdigest(),
                    hashlib.sha256(ca.encode()).hexdigest(),
                )
                client = GCSHistoryWitness(
                    witness, ca_pem=ca.encode(), access_token=lambda: WITNESS_TOKEN
                )
                try:
                    deny_history_witness(client)
                finally:
                    client.close()
                denied = copy.deepcopy(expected["checkpoint"])
                # Loss of a witness reply may fence the original client before
                # it can retire remotely. The separate fixture operator first
                # commits outside denial, then revokes and fences SQL consent.
                if mode != "success":
                    sql(
                        identifier,
                        "BEGIN; UPDATE ciq_agent_history.consent SET enabled=false; "
                        "UPDATE ciq_agent_history.attempt SET fenced=true WHERE NOT fenced; "
                        "COMMIT;",
                    )
                run(
                    "docker",
                    "exec",
                    "-i",
                    "-u",
                    "postgres",
                    clinical,
                    "pg_restore",
                    "--clean",
                    "--if-exists",
                    "--exit-on-error",
                    "-p",
                    "5432",
                    "-d",
                    database,
                    input=backup,
                    timeout=25,
                )
                assert clinical_state(clinical, material) == "staged|0"
                scenario(
                    "recovery",
                    identifier,
                    store,
                    directory,
                    namespace,
                    hosts,
                    ca,
                    raw,
                    events,
                    expected,
                    material=material,
                    ready_record=initial.record,
                    trust=trust,
                )
                assert expected["checkpoint"] == denied
                assert events.count("provider-post") == int(mode != "issue-ack")
                assert clinical_state(clinical, material) == "staged|0"
                assert capture_single_call_history(descriptor, owner_uid=53003, pin=pin) == observed
                print(
                    f"PASS: real product DB restore ({mode}) after outside denial; "
                    "new installed pair refused; no repeat POST",
                    flush=True,
                )
    finally:
        run("ip", "address", "del", PROVIDER_ADDRESS + "/32", "dev", "lo")


def inside(identifier, namespace, directory, record, clinical=None):
    assert sys.prefix == str(INSTALL / "venv")
    assert set(name for _, name in socket.if_nameindex()) == {"lo"}
    assert os.readlink(namespace) == os.readlink("/proc/self/ns/net")
    assert not Path("/proc/net/route").read_text().splitlines()[1:]
    assert not Path("/proc/swaps").read_text().splitlines()[1:]
    assert Path("/proc/sys/fs/suid_dumpable").read_text().strip() == "0"
    raw = record.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PINS.runtime
    hosts = directory / "hosts"
    names = "127.0.0.1 localhost " + IAM_HOST + " " + GCS_HOST + "\n"
    if ANTHROPIC:  # The exchange looks the name up; the model call uses its pinned address.
        names += PROVIDER_ADDRESS + " " + PROVIDER_HOST + "\n"
    write(hosts, names.encode(), 0o644)
    ca, leaf, key = certificates(directory)
    store = setup_database(identifier, leaf, key)
    write(ETC / "runtime.json", raw)
    events, expected = [], {}
    server, thread = fake_services(leaf, key, events, expected)
    try:
        if clinical:
            mount("--bind", hosts, "/etc/hosts")
            try:
                full_journey(
                    identifier,
                    clinical,
                    store,
                    directory,
                    namespace,
                    hosts,
                    ca,
                    leaf,
                    key,
                    raw,
                    events,
                    expected,
                )
            finally:
                unmount("/etc/hosts")
            return
        for mode in ("missing-witness", "wrong-expiry", "wrong-invocation", "material-refused"):
            try:
                scenario(
                    mode, identifier, store, directory, namespace, hosts, ca, raw, events, expected
                )
            except (AssertionError, RuntimeError):
                if mode == "material-refused":
                    raise  # Never run a second claim over this diagnostic state.
                try:
                    scenario(
                        mode,
                        identifier,
                        store,
                        directory,
                        namespace,
                        hosts,
                        ca,
                        raw,
                        events,
                        expected,
                        diagnostic=True,
                    )
                except (AssertionError, RuntimeError) as failure:
                    print(f"Diagnostic-only result: {failure}", flush=True)
                raise
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()
        assert not thread.is_alive()
        (ETC / "runtime.json").unlink()


def disable_fixture_swap(cleanup):
    """Meet the real no-swap gate on the exclusively owned GitHub runner."""
    entries = [line.split() for line in Path("/proc/swaps").read_text().splitlines()[1:]]
    available = next(
        line.split()[1]
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemAvailable:")
    )
    assert int(available) > sum(int(entry[3]) for entry in entries) + 524288
    for device, _kind, _size, _used, priority in entries:
        assert device.startswith("/") and "\\" not in device
        run("swapoff", "--", device, timeout=20)
        flags = ("--priority", priority) if int(priority) >= 0 else ()
        cleanup.callback(run, "swapon", *flags, "--", device, timeout=20)
    assert not Path("/proc/swaps").read_text().splitlines()[1:]


def main():
    guard()
    assert os.environ.get("CIQ_AGENT_INSTALLED_PAIR_TEST") == "1"
    assert os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
    signal.signal(signal.SIGTERM, interrupted)
    if sys.argv[1:2] == ["--inside"]:
        identifier, namespace, directory, record, *clinical = sys.argv[2:]
        inside(identifier, Path(namespace), Path(directory), Path(record), *clinical)
        return
    staging, record = map(Path, sys.argv[1:])
    assert staging.name == "_data" and staging.parent.name.startswith("ciq-original-")
    assert staging.parent.parent == Path("/var/lib/docker/volumes")
    assert hashlib.sha256(record.read_bytes()).hexdigest() == PINS.runtime
    assert not any(p.exists() or p.is_symlink() for p in (ETC, RUN, JOURNAL, INSTALL))
    previous_core = Path("/proc/sys/fs/suid_dumpable").read_text().strip()
    prepare_controllers()
    with ExitStack() as cleanup:
        disable_fixture_swap(cleanup)
        if previous_core != "0":
            run("sysctl", "-w", "fs.suid_dumpable=0")
            cleanup.callback(run, "sysctl", "-w", f"fs.suid_dumpable={previous_core}")
        for path in (ETC, RUN):
            path.mkdir(mode=0o700)
            cleanup.callback(path.rmdir)
        directory = cleanup.enter_context(
            tempfile.TemporaryDirectory(prefix="ciq-pair-", dir="/run")
        )
        full = os.environ.get("CIQ_AGENT_FULL_PAIR_TEST") == "1"
        if full:
            opt = Path(directory) / "opt"
            opt.mkdir(mode=0o755)
            opt.chmod(0o755)
            target = opt / INSTALL.name
        else:
            target = INSTALL
        target.mkdir(mode=0o755)
        cleanup.callback(target.rmdir)
        mount("-t", "tmpfs", "-o", "size=320m,mode=755,nosuid,nodev", "ciq-pair-runtime", target)
        cleanup.callback(unmount, target)
        run("cp", "-a", "--", str(staging / "cashlessiq-agent") + "/.", str(target))
        mount("-o", "remount,ro,nosuid,nodev", target)
        identifier, namespace = cleanup.enter_context(postgres())
        clinical = []
        command = [str(RUNTIME_PYTHON)]
        if full:
            clinical_id, clinical_namespace = cleanup.enter_context(postgres(peer=identifier))
            assert os.readlink(namespace) == os.readlink(clinical_namespace)
            clinical.append(clinical_id)
            command = [
                "/bin/bash",
                "-euc",
                'mount --rbind "$1" /opt; shift; exec "$@"',
                "ciq-private-opt",
                str(opt),
                *command,
            ]
        subprocess.run(
            (
                "nsenter",
                "--net=" + str(namespace),
                "unshare",
                "--mount",
                "--propagation",
                "private",
                *command,
                "-B",
                "-m",
                "scripts.test_agent_installed_pair",
                "--inside",
                identifier,
                str(namespace),
                directory,
                str(record),
                *clinical,
            ),
            cwd=ROOT,
            check=True,
            timeout=(240 if ANTHROPIC else 180) if clinical else 90,
        )
    print("PASS: paired fixture configuration, network and runtime removed", flush=True)


if __name__ == "__main__":
    main()
