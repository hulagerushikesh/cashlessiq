"""Explicit one-window, synthetic installed-pair operator for the two-VM test.

The fixed reviewed runtime and original two entry units are used unchanged.
Only the protected operator transfers transient credentials through stdin;
public fixture receipts are returned to it before and after each invocation.
"""

import base64
import hashlib
import json
import os
import re
import shutil
import signal
import ssl
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import time
from uuid import UUID, uuid4

from scripts import agent_test_clinical as clinical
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
from scripts.agent_test_tcp_relay import (
    HISTORY_IP,
    IsolatedRelay,
    hosts_bytes,
    isolated,
    live_targets,
)
from scripts.verify_agent_acceptance_artifacts import COMPOSED_FIX, RELEASES, fixture_release

BASE = Path("/run/ciq-full-live")
SOURCE = BASE / "source"
REVIEWED = BASE / "reviewed"
RECORD = BASE / "artifacts/runtime/agent-runtime.json"
ERROR = "bounded synthetic guest unavailable"
ROOTS = (
    JOURNAL,
    Path("/run/ciq-agent-host"),
    Path("/run/ciq-agent-custody"),
    Path("/run/ciq-agent-single-call"),
    Path("/run/ciq-agent-provider"),
)


def require(value):
    if not value:
        raise RuntimeError(ERROR)


def digest(value):
    return hashlib.sha256(value).hexdigest()


def ci_fixture():
    if os.environ.get("CIQ_GCP_FIXTURE_ONLY") != "1":
        return False
    require(
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("GITHUB_REPOSITORY") == "hulagerushikesh/cashlessiq"
        and os.environ.get("CIQ_AGENT_INSTALLED_PAIR_TEST") == "1"
    )
    return True


def interrupted(_signum, _frame):
    raise KeyboardInterrupt()


def emit(kind, document):
    print("CIQ_" + kind + " " + json.dumps(document, separators=(",", ":")), flush=True)


def receive(action):
    raw = sys.stdin.buffer.readline(24001)
    require(0 < len(raw) <= 24000 and raw.endswith(b"\n"))
    doc = json.loads(raw)
    require(type(doc) is dict and doc.get("action") == action)
    if action.startswith("run"):
        require(
            set(doc) == {"action", "expires_at", "passwords", "delegation_token"}
            and type(doc["expires_at"]) is int
            and 45 < doc["expires_at"] - time() <= 120
            and type(doc["passwords"]) is list
            and len(doc["passwords"]) == 3
            and len(set(doc["passwords"])) == 3
            and all(re.fullmatch(r"[a-f0-9]{64}", password) for password in doc["passwords"])
            and type(doc["delegation_token"]) is str
            and 16 <= len(doc["delegation_token"]) <= 8192
        )
    else:
        require(set(doc) == {"action"})
    return doc


def docker(*args, input=None, timeout=15):
    return run("docker", *args, input=input, timeout=timeout)


def cached_clinical_image():
    # Compose down removes the preview container but retains its image and
    # database volume. Resolve the reviewed Compose image to a local ID.
    reference = "postgres:17-bookworm"
    image, platform, architecture = (
        docker("image", "inspect", "--format", "{{.Id}} {{.Os}} {{.Architecture}}", reference)
        .decode()
        .split()
    )
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", image)
            and (platform, architecture) == ("linux", "amd64"))
    originals = (
        docker(
            "ps",
            "-aq",
            "--no-trunc",
            "--filter",
            "label=com.docker.compose.project=cashlessiq-owner-preview",
            "--filter",
            "label=com.docker.compose.service=db",
        )
        .decode()
        .splitlines()
    )
    require(len(originals) <= 1)
    if originals:
        original = originals[0]
        require(re.fullmatch(r"[a-f0-9]{64}", original))
        require(
            docker("inspect", "--format",
                   "{{.State.Running}} {{.Config.Image}} {{.Image}}", original)
            .decode().strip() == f"false {reference} {image}"
        )
    return image


@contextmanager
def clinical_container():
    # Create only from the already cached image ID. No pull, build, preview
    # container dependency or attachment of the owner's retained volume.
    image = cached_clinical_image()
    print("PASS: reviewed cached PostgreSQL image selected", flush=True)
    name = "ciq-full-clinical-" + uuid4().hex
    write(BASE / "clinical-container-name", name.encode())
    identifier = (
        docker(
            "create",
            "--pull=never",
            "--restart=no",
            "--name",
            name,
            "--label",
            "ciq.synthetic-session=" + name,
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
                value
                for cap in ("SETUID", "SETGID", "CHOWN", "DAC_OVERRIDE", "FOWNER")
                for value in ("--cap-add", cap)
            ),
            "--security-opt",
            "no-new-privileges",
            "--tmpfs",
            "/var/lib/postgresql/data:rw,nosuid,nodev,noexec,size=192m,mode=755",
            "--tmpfs",
            "/var/run/postgresql:rw,nosuid,nodev,noexec,size=4m,mode=777",
            "--tmpfs",
            "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
            "--env",
            "POSTGRES_PASSWORD=ciq-disposable-agent-ledger",
            "--env",
            "POSTGRES_INITDB_ARGS=--auth-local=trust --auth-host=scram-sha-256",
            image,
            "-c",
            "listen_addresses=127.0.0.1",
            "-c",
            "shared_buffers=16MB",
        )
        .decode()
        .strip()
    )
    require(re.fullmatch(r"[a-f0-9]{64}", identifier))
    write(BASE / "clinical-container-id", identifier.encode())
    try:
        host = json.loads(docker("inspect", "--format", "{{json .HostConfig}}", identifier))
        require(
            host["NetworkMode"] == "none"
            and not host["PortBindings"]
            and not host["Binds"]
            and host["ReadonlyRootfs"]
            and not host["Privileged"]
            and host["Memory"] == host["MemorySwap"] == 512 * 1024 * 1024
            and host["RestartPolicy"]["Name"] == "no"
            and host["PidsLimit"] == 64
        )
        require(
            all(
                row["Type"] == "tmpfs"
                for row in json.loads(docker("inspect", "--format", "{{json .Mounts}}", identifier))
            )
        )
        docker("start", identifier)

        def ready():
            try:
                return docker(
                    "exec", identifier, "cat", "/proc/1/comm"
                ).strip() == b"postgres" and docker(
                    "exec", identifier, "pg_isready", "-U", "postgres"
                ).strip().endswith(b"accepting connections")
            except subprocess.CalledProcessError:
                return False

        wait_for(ready, "Synthetic database readiness", seconds=30)
        pid = int(docker("inspect", "--format", "{{.State.Pid}}", identifier))
        require(
            pid > 1
            and docker("inspect", "--format", "{{.State.OOMKilled}}", identifier).strip()
            == b"false"
        )
        namespace = f"/proc/{pid}/ns/net"
        require(os.readlink(namespace) != os.readlink("/proc/self/ns/net"))
        enter = ("nsenter", "--net=" + namespace)
        for address in (HISTORY_IP, clinical.PROVIDER_ADDRESS):
            run(*enter, "ip", "address", "add", address + "/32", "dev", "lo")
        print("PASS: existing cached image, isolated synthetic PostgreSQL container", flush=True)
        yield identifier, namespace
    finally:
        docker("rm", "-f", identifier, timeout=20)
        require(not docker("ps", "-aq", "--no-trunc", "--filter", "id=" + identifier))
        (BASE / "clinical-container-id").unlink()
        (BASE / "clinical-container-name").unlink()
        print("PASS: synthetic PostgreSQL container retired", flush=True)


def clinical_query(identifier, material, command):
    database = material["custody"]["database"]
    require(re.fullmatch(r"ciq_controller_[a-f0-9]{24}", database))
    return (
        docker(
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
            database,
            input=command.encode(),
        )
        .decode()
        .strip()
    )


def clinical_state(identifier, material):
    return clinical_query(
        identifier,
        material,
        "SELECT phase,(SELECT count(*) FROM "
        "ciq_agent_single_call.comparison) FROM ciq_agent_single_call.authorization;",
    )


def certificate(directory):
    ca, ca_key, leaf, key, csr = (
        directory / name
        for name in ("ca.pem", "ca.key", "provider.pem", "provider.key", "provider.csr")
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
        "-days",
        "1",
        "-subj",
        "/CN=CashlessIQ synthetic test CA",
        "-addext",
        "basicConstraints=critical,CA:TRUE",
        "-keyout",
        str(ca_key),
        "-out",
        str(ca),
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
        "-subj",
        "/CN=" + clinical.PROVIDER_HOST,
        "-keyout",
        str(key),
        "-out",
        str(csr),
    )
    extensions = directory / "extensions"
    write(
        extensions,
        (
            "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
            "extendedKeyUsage=serverAuth\nsubjectAltName=DNS:" + clinical.PROVIDER_HOST + "\n"
        ).encode(),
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
    trust = directory / "ssl"
    trust.mkdir(mode=0o755)
    trust.chmod(0o755)
    (trust / "certs").mkdir(mode=0o755)
    write(trust / "cert.pem", ca.read_bytes(), 0o644)
    (trust / "cert.pem").chmod(0o644)
    return leaf, key, trust


@contextmanager
def provider(identifier, material, leaf, key):
    events = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            if (
                self.path != "/api/v2/cortex/agent:run"
                or self.headers.get("Host") != clinical.PROVIDER_HOST
                or self.headers.get("Authorization") != "Bearer " + clinical.PROVIDER_TOKEN
                or self.headers.get("X-Snowflake-Authorization-Token-Type")
                != "PROGRAMMATIC_ACCESS_TOKEN"
                or not 0 < length <= 256000
                or self.rfile.read(length) != material["body"].encode()
                or clinical_state(identifier, material) != "checkpointed|0"
                or events.count("post")
            ):
                events.append("refused")
                self.send_error(400)
                return
            events.append("post")
            payload = material["response"].encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(leaf, key)
    context.set_servername_callback(
        lambda _sock, name, _ctx: events.append(
            "tls" if name == clinical.PROVIDER_HOST else "refused"
        )
    )
    server = HTTPServer((clinical.PROVIDER_ADDRESS, 443), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield events
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()
        require(not thread.is_alive())


def enrollment(pin, profile, ready_record):
    from ciq_api.agent_history_connection import HistoryConnectionProfile
    from ciq_api.agent_history_credentials import enrollment_digest
    from ciq_api.agent_history_gcs_witness import GCSWitnessProfile

    identity = profile["identity"]
    installation = identity["installation"]
    store = UUID(installation["store_id"])
    principals = {row["channel"]: row for row in identity["principals"]}
    ca = (BASE / "history-ca.crt").read_bytes()
    require(digest(ca) == profile["ca_sha256"])
    roots = b"".join(
        p.read_bytes()
        for p in sorted(Path("/usr/share/ca-certificates/mozilla").glob("GTS_Root_R*.crt"))
    )
    fixture = ci_fixture()
    if fixture:
        roots = (BASE / "fixture-google-ca.crt").read_bytes()
    require((1 if fixture else 1024) <= len(roots) <= 262144)
    profiles = tuple(
        HistoryConnectionProfile(
            profile["hostname"],
            HISTORY_IP,
            5432,
            installation["database_name"],
            int(installation["database_oid"]),
            principals[channel]["login_name"],
            int(principals[channel]["login_oid"]),
            store,
            channel,
            digest(ca),
        )
        for channel in ("writer", "recovery", "host")
    )
    witness = GCSWitnessProfile(
        profile["bucket"], store, digest(pin.canonical().encode()), digest(roots)
    )
    record = RECORD.read_bytes()
    if fixture:
        pins = fixture_release()
    elif (BASE / "runtime-release").is_file():
        release = (BASE / "runtime-release").read_text().strip()
        require(release in {"composed-fix", "latency-fix", "cursor-fix", "bracket-fix",
                            "checkpoint-fix", "source-close-fix", "reservation-fix",
                            "fast-start-fix"})
        pins = RELEASES[release]
    else:
        pins = COMPOSED_FIX
    require(digest(record) == pins.runtime)
    runtime = json.loads(record)
    doc = {
        "schema": "ciq-installed-enrollment-v1",
        "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
        "os_release_sha256": digest(Path("/usr/lib/os-release").read_bytes()),
        "pin": json.loads(pin.canonical()),
        "history_profiles": [asdict(p) for p in profiles],
        "witness_profile": asdict(witness),
        "iam_profile": {"service_account": profile["witness"], "ca_sha256": digest(roots)},
        "history_ca_pem": ca.decode("ascii"),
        "witness_ca_pem": roots.decode("ascii"),
        "iam_ca_pem": roots.decode("ascii"),
        "runtime": {
            **{
                k: runtime[k]
                for k in ("revision", "wheel_manifest_sha256", "native_manifest_sha256")
            },
            "record_sha256": pins.runtime,
        },
        "ready_sha256": digest(ready_record),
    }
    return doc, enrollment_digest(profiles, witness)


def run_pair(namespace, hosts, trust, material, doc, enrollment_sha, credentials, *, success):
    names = ["ciq-single-attempt-" + uuid4().hex + ".service" for _ in range(2)]
    source, coordinator = names
    fifo = BASE / (source + ".fifo")
    os.mkfifo(fifo, mode=0o600)
    paths = []
    config = ETC / "single-call.json"
    require(not config.exists() and not config.is_symlink())
    # Independently bounded original unit identities, public receipt for cleanup.
    marker = BASE / (source + ".units")
    write(marker, "\n".join(names).encode())
    payload = {
        "pin_sha256": doc["witness_profile"]["pin_sha256"],
        "enrollment_sha256": enrollment_sha,
        "credentials": {k: credentials[k] for k in ("expires_at", "passwords", "delegation_token")},
        "material": {"custody": material["custody"], "provider_token": clinical.PROVIDER_TOKEN},
    }
    template = REVIEWED / "deploy/agent-controller/systemd/ciq-single-attempt.service.example"
    alias = BASE / "opt" if ci_fixture() else None
    diagnostic = ci_fixture() and os.environ.get("CIQ_AGENT_PAIR_DIAGNOSTIC") == "1"
    traces = {
        name: BASE / (name + ".trace") for name in names
    } if diagnostic else {}
    original_coordinator = None
    try:
        paths.append(
            unit(
                source, namespace, hosts, fifo=fifo, trust=trust, template=template,
                opt_alias=alias, diagnostic=traces.get(source)
            )
        )
        paths.append(
            unit(coordinator, namespace, hosts, trust=trust, template=template, opt_alias=alias,
                 diagnostic=traces.get(coordinator))
        )
        systemctl("daemon-reload")
        systemctl("start", "--no-block", source)
        feed(fifo, json.dumps(payload).encode())
        fifo.unlink()
        wait_for(lambda: SOCKET.is_socket(), "Original source socket missing")
        original = state(source)
        require(original["ActiveState"] == "active" and original["MainPID"] != "0")
        doc["operator"] = {"unit": source, "invocation_id": original["InvocationID"]}
        write(config, json.dumps(doc, default=str).encode())
        systemctl("start", "--no-block", coordinator)
        if success:

            def invocation():
                value = state(coordinator)["InvocationID"]
                return value if re.fullmatch(r"[a-f0-9]{32}", value) and value != "0" * 32 else None

            original_coordinator = wait_for(invocation, "Original coordinator invocation missing")
            wait_for(
                lambda: successful_retirement(coordinator, original_coordinator),
                "Original coordinator publication not confirmed",
                seconds=45,
            )
            wait_for(
                lambda: successful_retirement(source, original["InvocationID"]),
                "Original source success not confirmed",
                seconds=8,
            )
        else:
            assert_retired(
                wait_for(
                    lambda: finished(coordinator), "Recovery coordinator not retired", seconds=45
                ),
                coordinator,
            )
            assert_retired(
                wait_for(lambda: finished(source), "Recovery source not retired"), source
            )
        require(not SOCKET.exists() and not SOCKET.is_symlink())
    except Exception:
        for label, name in zip(("source", "coordinator"), names, strict=True):
            trace = traces.get(name)
            if trace is not None and trace.is_file():
                print(f"Diagnostic-only {label} exception coordinates:",
                      file=sys.stderr, flush=True)
                for line in trace.read_text().splitlines()[-40:]:
                    if re.fullmatch(r"agent_[a-z_]+\.py:[0-9]+:[A-Za-z_]+", line):
                        print(line, file=sys.stderr, flush=True)
        for label, name in zip(("source", "coordinator"), names, strict=True):
            try:
                result = state(name)
            except Exception:
                print(f"FAIL: fixture {label} lifecycle unavailable", flush=True)
                continue
            # Report only systemd's bounded lifecycle fields. No process output,
            # unit environment, credential material or clinical payload is logged.
            active, outcome, status = (
                result.get(key, "") for key in ("ActiveState", "Result", "ExecMainStatus")
            )
            if (re.fullmatch(r"[a-z-]{1,24}", active)
                    and re.fullmatch(r"[a-z-]{1,24}", outcome)
                    and re.fullmatch(r"[0-9]{1,4}", status)):
                print(f"FAIL: fixture {label} state {active} result {outcome} status {status}",
                      flush=True)
            if label == "coordinator":
                invocation_id = original_coordinator or result.get("InvocationID", "")
                report_coordinator_refusal(invocation_id)
            if ci_fixture():
                print(
                    "Fixture unit result:", name,
                    {key: result.get(key) for key in ("ActiveState", "Result", "ExecMainStatus")},
                    file=sys.stderr, flush=True,
                )
        raise
    finally:
        errors = []
        for name, path in zip(names[: len(paths)], paths, strict=True):
            try:
                systemctl("stop", name)
                require(not (Path("/sys/fs/cgroup/system.slice") / name).exists())
                subprocess.run(
                    ("/usr/bin/systemctl", "reset-failed", name),
                    capture_output=True,
                    check=False,
                    timeout=5,
                )
                path.unlink()
            except Exception:
                errors.append(name)
        systemctl("daemon-reload")
        config.unlink(missing_ok=True)
        fifo.unlink(missing_ok=True)
        require(not errors)
        marker.unlink()


def report_coordinator_refusal(invocation_id):
    if not re.fullmatch(r"[a-f0-9]{32}", invocation_id) or invocation_id == "0" * 32:
        return
    try:
        run("journalctl", "--sync", timeout=5)
        raw = run("journalctl", "--no-pager", "-o", "cat", "-n", "20",
                  "_SYSTEMD_INVOCATION_ID=" + invocation_id, "_UID=0", timeout=5)
    except (OSError, subprocess.SubprocessError):
        return
    for line in raw.splitlines():
        matched = re.fullmatch(
            rb"ciq_agent_coordinator_refusal ((?:agent_[a-z_]+:[0-9]{1,5}|unconfirmed)"
            rb"(?: (?:receipt|provider) (?:ready|waiting) [0-9]{1,5}ms [0-9]{1,4}checks)?)", line
        )
        if matched:
            print("FAIL: coordinator refusal " + matched.group(1).decode("ascii"), flush=True)
            return


def inside(identifier, namespace):
    from ciq_api.agent_single_call_history_files import capture_single_call_history
    from ciq_api.agent_single_call_journal import ReviewedCallPin
    from ciq_api.agent_single_call_recovery import assess_single_call_history

    isolated(namespace)
    profile = json.loads((BASE / "profile.json").read_text())
    approval = (BASE / "operator-approval.json").read_bytes()
    leaf, key, trust = certificate(BASE)
    hosts = BASE / "hosts"
    write(hosts, hosts_bytes(), 0o644)
    require(not any(path.exists() or path.is_symlink() for path in (ETC, RUN, *ROOTS)))
    for path in (ETC, RUN):
        path.mkdir(mode=0o700)
    write(ETC / "runtime.json", RECORD.read_bytes())
    confirmed = False
    try:
        with (
            clinical.prepare(
                REVIEWED,
                approval_sha256=digest(approval),
                provider_sha256=digest(leaf.read_bytes()),
            ) as material,
            fixture_identities(),
        ):
            pin = ReviewedCallPin.model_validate_json(json.dumps(material["custody"]["pin"]))
            database = material["custody"]["database"]
            backup = docker(
                "exec", "-u", "postgres", identifier, "pg_dump", "-Fc", "-d", database, timeout=20
            )
            require(backup.startswith(b"PGDMP") and len(backup) < 8_000_000)
            with (
                retained_journal(pin, retain_paths=True) as (descriptor, initial),
                provider(identifier, material, leaf, key) as events,
            ):
                doc, enrollment_sha = enrollment(pin, profile, initial.record)
                emit(
                    "READY",
                    {
                        "pin": pin.canonical(),
                        "record": initial.record.decode(),
                        "ready_sha256": digest(initial.record),
                        "pin_sha256": digest(pin.canonical().encode()),
                    },
                )
                run_pair(
                    namespace,
                    hosts,
                    trust,
                    material,
                    doc,
                    enrollment_sha,
                    receive("run"),
                    success=True,
                )
                require(
                    events == ["tls", "post"]
                    and clinical_state(identifier, material) == "published|1"
                )
                product = material["product_schema"]
                require(re.fullmatch(r"test_[a-f0-9]{32}", product))
                for name, count in material["counts"].items():
                    require(
                        name in clinical.TABLES
                        and clinical_query(
                            identifier, material, f'SELECT count(*) FROM "{product}"."{name}";'
                        )
                        == str(count)
                    )
                require(
                    clinical_query(
                        identifier,
                        material,
                        f"SELECT version FROM {product}.review_case WHERE request_id='REQ-FAKE-0';",
                    )
                    == "0"
                )
                observed = capture_single_call_history(descriptor, owner_uid=53003, pin=pin)
                rollback = assess_single_call_history(
                    initial.image,
                    pin=pin,
                    retained=observed.record,
                    retained_sha256=digest(observed.record),
                )
                require(rollback.outcome == "quarantined" and not rollback.dispatch_allowed)
                emit(
                    "PUBLISHED",
                    {
                        "record": observed.record.decode(),
                        "sha256": digest(observed.record),
                        "image": base64.b64encode(observed.image).decode(),
                        "provider_posts": 1,
                        "clinical_phase": "published",
                        "ready_rollback": rollback.outcome,
                    },
                )
                receive("restore")  # Independent operator has confirmed outside denial first.
                docker(
                    "exec",
                    "-i",
                    "-u",
                    "postgres",
                    identifier,
                    "pg_restore",
                    "--clean",
                    "--if-exists",
                    "--exit-on-error",
                    "-d",
                    database,
                    input=backup,
                    timeout=25,
                )
                require(clinical_state(identifier, material) == "staged|0")
                emit("RESTORED", {"clinical_phase": "staged", "provider_posts": 1})
                run_pair(
                    namespace,
                    hosts,
                    trust,
                    material,
                    doc,
                    enrollment_sha,
                    receive("run-recovery"),
                    success=False,
                )
                require(
                    events == ["tls", "post"]
                    and clinical_state(identifier, material) == "staged|0"
                    and capture_single_call_history(descriptor, owner_uid=53003, pin=pin)
                    == observed
                )
                emit(
                    "RECOVERED",
                    {
                        "clinical_phase": "staged",
                        "provider_posts": 1,
                        "record_sha256": digest(observed.record),
                        "original_units_retired": True,
                    },
                )
                receive("retire")
        confirmed = True
    finally:
        if confirmed:
            for path in (*ROOTS, ETC, RUN):
                shutil.rmtree(path)
            print("PASS: synthetic original runtime state and identities retired", flush=True)
        else:
            print("FAIL: full fixture incomplete; retain original guest evidence", flush=True)


def main():
    require(sys.platform == "linux" and os.geteuid() == 0 and sys.prefix == str(INSTALL / "venv"))
    signal.signal(signal.SIGTERM, interrupted)
    if len(sys.argv) == 4 and sys.argv[1] == "--inside":
        inside(sys.argv[2], sys.argv[3])
        return
    require(sys.argv[1:] in ([], ["--preflight"]))
    require(os.readlink("/proc/self/ns/net") == os.readlink("/proc/1/ns/net"))
    print("PASS: original fixture interpreter and execution namespace", flush=True)
    # Existing e2-small only. A full fixture adds a bounded DB container and
    # original units after the owned preview has been stopped.
    memory = next(
        line.split()[1]
        for line in Path("/proc/meminfo").read_text().splitlines()
        if line.startswith("MemAvailable:")
    )
    if int(memory) < 1048576:
        print("FAIL: fixture available memory below one GiB", flush=True)
        raise RuntimeError(ERROR)
    print("PASS: fixture memory gate", flush=True)
    if sys.argv[1:] == ["--preflight"]:
        try:
            cached_clinical_image()
        except Exception:
            print("FAIL: reviewed cached PostgreSQL image unavailable", flush=True)
            raise
        print("PASS: reviewed cached PostgreSQL image selected", flush=True)
        return
    with (
        clinical_container() as (identifier, namespace),
        IsolatedRelay(namespace, live_targets(), source_address=("10.42.0.2", 0)) as relay,
    ):
        subprocess.run(
            (
                "nsenter",
                "--net=" + namespace,
                str(RUNTIME_PYTHON),
                "-B",
                "-m",
                "scripts.agent_gcp_full_guest",
                "--inside",
                identifier,
                namespace,
            ),
            cwd=SOURCE,
            check=True,
            timeout=720,
        )
        counts = {tag.decode(): count for tag, count in relay.counts.items()}
    emit("RELAY_RETIRED", {"connections": counts})
    print("PASS: full bounded fixture retired", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:
        print("FAIL: bounded synthetic guest refused", flush=True)
        if ci_fixture():
            import traceback

            # Print source coordinates only, never exception arguments or local values.
            for frame in traceback.extract_tb(error.__traceback__):
                print(f"Fixture failure: {Path(frame.filename).name}:{frame.lineno} {frame.name}",
                      file=sys.stderr)
        raise SystemExit("FAIL: bounded synthetic guest refused") from None
