"""Run the verified installed entries under separate PID 1 units in disposable CI."""

import hashlib
import json
import os
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
from contextlib import ExitStack, contextmanager
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import BytesParser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import monotonic, sleep, time
from urllib.parse import quote, urlencode
from uuid import uuid4

from scripts.test_agent_receipt_peer import docker, interrupted
from scripts.test_agent_single_call_cgroup import guard, prepare_controllers
from scripts.test_agent_single_call_runtime import mount, unmount
from scripts.verify_agent_acceptance_artifacts import fixture_release

ROOT = Path(__file__).resolve().parents[1]
INSTALL = Path("/opt/cashlessiq-agent")
RUNTIME_PYTHON = INSTALL / "venv/bin/python"
ETC = Path("/etc/cashlessiq-agent")
RUN = Path("/run/cashlessiq-agent")
SOCKET = RUN / "operator.sock"
JOURNAL = Path("/var/lib/cashlessiq-agent")
UNIT_TEMPLATE = ROOT / "deploy/agent-controller/systemd/ciq-single-attempt.service.example"
ROLES = ("writer", "recovery", "host")
DATABASE = "ciq_offline_pair"
PG = "postgres:17-bookworm"
PG_HOME = "/var/lib/postgresql/data"
IAM_HOST = "iamcredentials.googleapis.com"
GCS_HOST = "storage.googleapis.com"
PG_HOST = "history.ciq.example"
ACCOUNT = "ciq-offline-only@cashlessiq-dev-rush.iam.gserviceaccount.com"
DELEGATION = "DUMMY-offline-delegation-token"
WITNESS_TOKEN = "DUMMY-offline-witness-token"
PINS = fixture_release()


def run(*args, input=None, timeout=10):
    return subprocess.run(
        args, input=input, capture_output=True, check=True, timeout=timeout
    ).stdout


def wait_for(condition, message, *, seconds=8):
    end = monotonic() + seconds
    while monotonic() < end:
        result = condition()
        if result:
            return result
        sleep(0.03)
    raise RuntimeError(message)


def write(path, data, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def sql(identifier, command, *, database=DATABASE):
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
def postgres():
    docker("pull", PG, timeout=100)
    identifier = (
        docker(
            "create",
            "--name",
            "ciq-installed-pair-" + uuid4().hex,
            "--network",
            "none",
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
            "POSTGRES_PASSWORD=ciq-unused-local-pair-superuser-password",
            "--env",
            "POSTGRES_INITDB_ARGS=--auth-local=trust --auth-host=scram-sha-256",
            PG,
            "-c",
            "listen_addresses=127.0.0.1",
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
        assert host["NetworkMode"] == "none" and not host["PortBindings"] and not host["Binds"]
        assert host["ReadonlyRootfs"] and not host["Privileged"]
        assert all(item["Type"] == "tmpfs" for item in config["Mounts"])
        docker("start", identifier)

        def ready():
            return (
                docker("exec", identifier, "cat", "/proc/1/comm", check=False).stdout
                == b"postgres\n"
                and docker(
                    "exec", identifier, "pg_isready", "-U", "postgres", check=False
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
        + ",".join("DNS:" + h for h in (PG_HOST, IAM_HOST, GCS_HOST))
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


def setup_database(identifier, leaf, key):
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
        INSERT INTO ciq_agent_history.installation SELECT 1,oid,datname,'{store}',true
          FROM pg_database WHERE datname=current_database();
        """,
    )
    for role in ROLES:
        login = "ciq_pair_" + role
        sql(
            identifier,
            f"""
            CREATE ROLE {login} NOLOGIN NOINHERIT;
            GRANT CONNECT ON DATABASE {DATABASE} TO {login};
            GRANT USAGE ON SCHEMA ciq_agent_history TO {login};
            GRANT EXECUTE ON FUNCTION ciq_agent_history.connection(uuid,text,text),
              ciq_agent_history.credential_lease(uuid,text,text,bigint) TO {login};
            INSERT INTO ciq_agent_history.principal SELECT '{role}',oid,rolname,true
              FROM pg_roles WHERE rolname='{login}';
            """,
        )
    sql(
        identifier,
        """
        GRANT EXECUTE ON FUNCTION ciq_agent_history.host(text,uuid,text,text,text),
          ciq_agent_history.checkpoint_open(text,uuid,text,bigint,text),
          ciq_agent_history.checkpoint_close(text,uuid,text,bigint,text,text) TO ciq_pair_host;
        """,
    )
    hba = (
        f"local all postgres trust\n"
        f"hostssl {DATABASE} ciq_pair_writer,ciq_pair_recovery,ciq_pair_host "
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


def systemctl(*args):
    return run("/usr/bin/systemctl", *args).decode().strip()


PROPERTIES = (
    "ActiveState",
    "SubState",
    "Result",
    "MainPID",
    "ExecMainPID",
    "ExecMainCode",
    "ExecMainStatus",
    "ControlGroup",
    "InvocationID",
    "NRestarts",
    "RuntimeMaxUSec",
)


def state(unit):
    data = systemctl("show", "--all", "--no-pager", "--property=" + ",".join(PROPERTIES), unit)
    return dict(line.split("=", 1) for line in data.splitlines())


def unit(name, namespace, hosts, fifo=None, diagnostic=None):
    path = Path("/run/systemd/system") / name
    content = UNIT_TEMPLATE.read_text()
    if fifo is not None:
        content = content.replace(
            "ExecStart=/opt/cashlessiq-agent/approved-coordinator",
            "ExecStart=/opt/cashlessiq-agent/approved-credential-source",
        )
        content = content.replace("StandardInput=null", f"StandardInput=file:{fifo}")
    if diagnostic is not None:
        entry = "approved-credential-source" if fifo is not None else "approved-coordinator"
        role = "source" if fifo is not None else "coordinator"
        probe = ROOT / "scripts/trace_agent_pair_fixture.py"
        content = content.replace(
            f"ExecStart={INSTALL}/{entry}", f"ExecStart={RUNTIME_PYTHON} -I -B {probe} {role}"
        )
        content = content.replace("StandardError=null", f"StandardError=file:{diagnostic}")
    content += f"\nNetworkNamespacePath={namespace}\nBindReadOnlyPaths={hosts}:/etc/hosts\n"
    write(path, content.encode(), mode=0o644)
    return path


def feed(fifo, payload):
    def connect():
        try:
            return os.open(fifo, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
        except OSError as error:
            import errno

            if error.errno != errno.ENXIO:
                raise
            return None

    fd = wait_for(connect, "Original source did not open its stdin FIFO", seconds=4)
    try:
        assert len(payload) < os.fpathconf(fd, "PC_PIPE_BUF")
        assert os.write(fd, payload) == len(payload)
    finally:
        os.close(fd)


def finished(name):
    value = state(name)
    if value["ActiveState"] in {"inactive", "failed"} and value["ExecMainPID"] != "0":
        return value


def assert_retired(value, name):
    expected = {
        "ActiveState": "failed",
        "MainPID": "0",
        "ControlGroup": "",
        "Result": "exit-code",
        "ExecMainCode": "1",
        "ExecMainStatus": "125",
        "NRestarts": "0",
        "RuntimeMaxUSec": "38s",
    }
    summary = {key: value.get(key) for key in expected}
    assert summary == expected, f"Unexpected original unit result: {summary}"
    assert not (Path("/sys/fs/cgroup/system.slice") / name).exists()


def successful_retirement(name, invocation):
    # PID 1 can collect successful units before another systemctl show sees
    # ExecMainPID. Match its retained success event to the original invocation.
    current = state(name)
    if current["ActiveState"] == "failed":
        raise RuntimeError("Original source exited with status " + current["ExecMainStatus"])
    if (
        current["ActiveState"] != "inactive"
        or current["MainPID"] != "0"
        or current["ControlGroup"]
        or (Path("/sys/fs/cgroup/system.slice") / name).exists()
    ):
        return False
    return bool(
        run(
            "journalctl",
            "-b",
            "--no-pager",
            "-o",
            "json",
            "-n",
            "1",
            "_PID=1",
            "UNIT=" + name,
            "INVOCATION_ID=" + invocation,
            "MESSAGE_ID=7ad2d189f7e94e70a38c781354912448",
        ).strip()
    )


def fixture_checkpoint(identifier, pin, witness):
    from ciq_api.agent_contracts import canonical_json
    from ciq_api.agent_history_witness import WitnessHead

    epoch = "b" * 64
    public_record = "DUMMY-public-ready-record"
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
          VALUES ('{operation}', 1, '{public_record}', '{digest}');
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


def fake_services(leaf, key, events, expected):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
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
            assert (before.status, head.status, head.sequence - before.sequence) in {
                ("ready", "pending", 0),
                ("pending", "ready", 1),
            }
            saved["metadata"] = replacement["metadata"]
            saved["generation"] = str(int(saved["generation"]) + 1)
            events.append("witness-" + head.status)
            self.reply(200, saved)

        def do_GET(self):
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
):
    from dataclasses import asdict
    from uuid import UUID

    from ciq_api.agent_history_connection import HistoryConnectionProfile
    from ciq_api.agent_history_credentials import enrollment_digest
    from ciq_api.agent_history_gcs_witness import FIELDS, GCSWitnessProfile

    from scripts.test_agent_acceptance_mount import synthetic_pin

    pin = synthetic_pin()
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
                PG_HOST, "127.0.0.1", 5432, DATABASE, db_oid, login, oid, UUID(store), role, sha
            )
        )
    witness = GCSWitnessProfile("ciq-offline-pair-witness", UUID(store), pin_sha, sha)
    ready_digest, expected["checkpoint"] = (
        fixture_checkpoint(identifier, pin, witness)
        if mode == "material-refused"
        else ("a" * 64, None)
    )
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
        "material": {"custody": {}, "provider_token": "DUMMY-unused-provider-token"},
    }
    source, coordinator = ["ciq-single-attempt-" + uuid4().hex + ".service" for _ in range(2)]
    fifo = directory / (mode + ".fifo")
    os.mkfifo(fifo, mode=0o600)
    paths = []
    trace_paths = [directory / (name + ".trace") for name in (source, coordinator)]
    try:
        paths.append(
            unit(source, namespace, hosts, fifo, diagnostic=trace_paths[0] if diagnostic else None)
        )
        paths.append(
            unit(coordinator, namespace, hosts, diagnostic=trace_paths[1] if diagnostic else None)
        )
        systemctl("daemon-reload")
        systemctl("start", "--no-block", source)
        feed(fifo, json.dumps(payload).encode())
        fifo.unlink()
        wait_for(lambda: SOCKET.is_socket(), "Installed credential source did not open its socket")
        original = state(source)
        assert original["ActiveState"] == "active" and original["MainPID"] != "0"
        override = "1" * 32 if mode == "wrong-invocation" else original["InvocationID"]
        doc["operator"] = {"unit": source, "invocation_id": override}
        config = ETC / "single-call.json"
        write(config, json.dumps(doc, default=str).encode())
        offset = len(events)
        before = docker("logs", identifier).stderr
        systemctl("start", "--no-block", coordinator)
        final = wait_for(lambda: finished(coordinator), "Installed coordinator did not retire")
        assert_retired(final, coordinator)
        if mode == "material-refused":
            wait_for(
                lambda: successful_retirement(source, original["InvocationID"]),
                "PID 1 did not confirm original source success",
            )
        else:
            assert_retired(
                wait_for(lambda: finished(source), "Installed source did not retire"), source
            )
        assert not SOCKET.exists() and not JOURNAL.exists()
        tail = docker("logs", identifier).stderr[len(before) :]
        expected_events = {
            "missing-witness": ["iam", "witness-missing"],
            "material-refused": [
                "iam",
                *(["witness-read", "witness-pending", "witness-ready"] * 2),
            ],
        }.get(mode, [])
        assert events[offset:] == expected_events, (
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
        else:
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.attempt;") == "0"
            assert sql(identifier, "SELECT count(*) FROM ciq_agent_history.record;") == "0"
        if not diagnostic:
            print(
                f"PASS: original installed pair {mode}; both units and socket retired", flush=True
            )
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


def inside(identifier, namespace, directory, record):
    assert sys.prefix == str(INSTALL / "venv")
    assert set(name for _, name in socket.if_nameindex()) == {"lo"}
    assert os.readlink(namespace) == os.readlink("/proc/self/ns/net")
    assert not Path("/proc/net/route").read_text().splitlines()[1:]
    assert not Path("/proc/swaps").read_text().splitlines()[1:]
    assert Path("/proc/sys/fs/suid_dumpable").read_text().strip() == "0"
    raw = record.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == PINS.runtime
    hosts = directory / "hosts"
    write(hosts, ("127.0.0.1 localhost " + IAM_HOST + " " + GCS_HOST + "\n").encode(), 0o644)
    ca, leaf, key = certificates(directory)
    store = setup_database(identifier, leaf, key)
    write(ETC / "runtime.json", raw)
    events, expected = [], {}
    server, thread = fake_services(leaf, key, events, expected)
    try:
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
        identifier, namespace, directory, record = sys.argv[2:]
        inside(identifier, Path(namespace), Path(directory), Path(record))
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
        for path in (INSTALL, ETC, RUN):
            path.mkdir(mode=0o755 if path == INSTALL else 0o700)
            cleanup.callback(path.rmdir)
        mount("-t", "tmpfs", "-o", "size=320m,mode=755,nosuid,nodev", "ciq-pair-runtime", INSTALL)
        cleanup.callback(unmount, INSTALL)
        run("cp", "-a", "--", str(staging / "cashlessiq-agent") + "/.", str(INSTALL))
        mount("-o", "remount,ro,nosuid,nodev", INSTALL)
        directory = cleanup.enter_context(
            tempfile.TemporaryDirectory(prefix="ciq-pair-", dir="/run")
        )
        identifier, namespace = cleanup.enter_context(postgres())
        subprocess.run(
            (
                "nsenter",
                "--net=" + str(namespace),
                str(RUNTIME_PYTHON),
                "-B",
                "-m",
                "scripts.test_agent_installed_pair",
                "--inside",
                identifier,
                str(namespace),
                directory,
                str(record),
            ),
            cwd=ROOT,
            check=True,
            timeout=90,
        )
    print("PASS: paired fixture configuration, network and runtime removed", flush=True)


if __name__ == "__main__":
    main()
