"""Disposable CI: three actual runner entries, restricted PostgreSQL and real TLS.

Interpreter selection, journal location and the worker's ephemeral CA are test
substitutions. Actual pinned TCP/TLS/HTTP runs only against synthetic loopback in
an unrouted namespace. No provider, native allocator, installed service, real
credential, owner data or host admission is exercised here. The separate native
journey job opts into the unchanged reviewed ELF and original role owners, with
fixed runtime/journal paths; its allocator and authority remain test-only.
"""

import os
import sys

import pytest

if not (
    sys.platform == "linux" and os.getuid() == 0
    and os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("GITHUB_REPOSITORY") == "hulagerushikesh/cashlessiq"
    and os.environ.get("CIQ_AGENT_CONTROLLER_TEST") == "1"
    and os.environ.get("CIQ_AGENT_RECEIPT_PEER_TEST") == "1"
    and os.environ.get("CIQ_AGENT_PEER_DATABASE_TEST") == "1"
):
    pytest.skip("Runner/SQL journey requires the disposable combined job", allow_module_level=True)

import hashlib
import json
import re
import shutil
import signal
import subprocess
from contextlib import ExitStack, suppress
from pathlib import Path
from uuid import uuid4

from single_call_fixtures import response_bytes
from single_call_tls_fixture import SyntheticTLS
from sqlalchemy import text
from test_agent_controller_capture import controller_database as controller_database
from test_agent_controller_capture import engine as engine
from test_agent_controller_capture import scope as scope
from test_agent_controller_capture import setup as setup
from test_agent_single_call_product_linux import installed as installed
from test_agent_single_call_product_linux import ready as ready
from test_agent_single_call_product_linux import rows
from test_agent_single_call_product_linux import single_call_material as single_call_material

from ciq_api import agent_single_call_supervisor as supervisor
from ciq_api.agent_provider_identity import IDENTITY, PLAN
from ciq_api.agent_provider_peer import ENDPOINT
from ciq_api.agent_single_call_peer import ENDPOINT as RECEIPT_ENDPOINT

HOST_FAULTS = ["authority-recovery", "authority-denied", "authority-receipt",
               "authority-provider", "authority-custody", "allocation-ack",
               "inputs-replaced", "inputs-allocation", "lease-replaced", "lease-unlocked",
               "runtime-writable", "recovery-receipt", "recovery-provider", "recovery-custody"]
NATIVE = os.environ.get("CIQ_AGENT_NATIVE_JOURNEY_TEST") == "1"


@pytest.fixture
def tls_fixture(tmp_path):
    with ExitStack() as stack:
        yield lambda *args: stack.enter_context(SyntheticTLS(tmp_path, *args))


@pytest.mark.parametrize("installed", ["fixed-schema"], indirect=True)
@pytest.mark.parametrize("single_call_material", ["pinned"], indirect=True)
@pytest.mark.parametrize("fault", [None, "database-identity", "disabled-sql", "issue-ack",
                                    "observe-ack", "invalid-answer", "tls-hostname",
                                    "tls-untrusted", "truncated-response", "http-error"]
                         + (HOST_FAULTS if NATIVE else []))
def test_actual_runner_sql_journey_keeps_one_issue_and_human_state(
    ready, single_call_material, tls_fixture, fault,
):
    s = ready
    snapshot, _, pin, body = single_call_material
    roots, children = [], {}
    native = os.environ.get("CIQ_AGENT_NATIVE_JOURNEY_TEST") == "1"
    journal_python = "/opt/cashlessiq-agent/python/tools/bin/python" if native else sys.executable
    directory = (Path("/var/lib/cashlessiq-agent/single-call/retained") if native
                 else RECEIPT_ENDPOINT.parents[1] / "storage/retained")
    token = "DUMMY-NOT-A-CREDENTIAL-" + uuid4().hex
    reply = response_bytes(snapshot, pin.operation_id)
    if fault == "invalid-answer":
        value = json.loads(reply)
        value["content"][0]["text"] = "DUMMY invalid answer"
        reply = json.dumps(value).encode()
    server = tls_fixture(pin, body, reply, token, fault)

    def private(path, raw, uid):
        with path.open("xb") as stream:
            stream.write(raw)
        path.chmod(0o600)
        os.chown(path, uid, uid)

    def retained_status():
        # Separate receipt-UID reader, after all actual runners have stopped.
        code = f"""
import os
from pathlib import Path
from ciq_api.agent_single_call_journal import ReviewedCallPin,SingleCallJournal
pin=ReviewedCallPin.model_validate_json({pin.model_dump_json()!r})
value=SingleCallJournal(Path({str(directory)!r}),pin).status()
os.write(1,(value.phase+':'+str(value.reserved_units)+':'+str(value.uncertain_units)).encode())
"""
        result = subprocess.run((journal_python, "-I", "-B", "-c", code), cwd="/",
            stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
            env={"LANG": "C.UTF-8"}, user=53003, group=53003, extra_groups=[])
        assert result.returncode == 0 and not result.stderr, "journal reader failed (redacted)"
        return result.stdout

    class Host:
        """Fixture allocation only; not the production PreparedHost adapter."""

        def __init__(self):
            self.ids, self.output, self.started = {}, {}, []

        def check(self):
            return True  # Synthetic fixture authority, never owner consent.

        def quiescent(self, role):
            child = children.get(role)
            if child is None:
                return True
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                return child.poll() is not None
            return False

        def start(self, role):
            self.started.append(role)
            child = subprocess.Popen((sys.executable, "-I", "-B", "-c", codes[role]),
                cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env={"LANG": "C.UTF-8"}, extra_groups=[0, 777], start_new_session=True)
            children[role] = child
            self.ids[role], self.output[role] = uuid4().hex, [b"", b""]
            for stream in (child.stdout, child.stderr):
                os.set_blocking(stream.fileno(), False)
            return self.ids[role]

        def observe(self, role):
            child = children[role]
            code = child.poll()
            for index, stream in enumerate((child.stdout, child.stderr)):
                try:
                    raw = os.read(stream.fileno(), 129)
                except BlockingIOError:
                    raw = b""
                self.output[role][index] += raw
            return supervisor.Observation(self.ids[role], code is None, code, *self.output[role])

        def stop(self, role):
            child = children.get(role)
            if child is not None:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                child.communicate(timeout=3)
            return self.quiescent(role)

    # Public fixture CA only in argv. The actual PAT remains in its private file
    # and the worker's original private control pipe, never argv/environment.
    worker = server.worker_code()
    provider = f"""
from ciq_api import agent_single_call_provider_runner as runner
from ciq_api import agent_provider_identity as identity,agent_https_process as process
identity.PYTHON=sys.executable  # Fixture interpreter; process supervision unchanged.
original=process.subprocess.Popen
def spawn(argv,**kwargs):
    assert argv==(sys.executable,'-I','-B','-m','ciq_api.agent_https_worker')
    return original((sys.executable,'-I','-B','-c',{worker!r}),**kwargs)
process.subprocess.Popen=spawn
sys.exit(runner.main())
"""
    receipt = f"""
from pathlib import Path
from ciq_api import agent_single_call_receipt_runner as runner,agent_single_call_peer as peer
runner.JOURNAL=Path({str(directory)!r})  # Invocation-owned fixture, not host storage.
original=peer._send
responses=0
def send(connection,marker,value,end):
    global responses
    if marker==peer._RESPONSE:
        responses+=1
        if responses=={1 if fault == 'issue-ack' else 2 if fault == 'observe-ack' else 0}:
            raise OSError('DUMMY lost retained ACK')
    return original(connection,marker,value,end)
peer._send=send
sys.exit(runner.main())
"""
    custody = "from ciq_api.agent_single_call_runner import main\nsys.exit(main())\n"
    codes = {role: "import os,sys\nsys.argv=['prepared-runner-fixture']\n"
             "from ciq_api.agent_single_call_identity import prepare_identity\n"
             + f"prepare_identity({role!r})\n" + code
             for role, code in {"receipt": receipt, "provider": provider,
                                "custody": custody}.items()}
    host = Host()
    if native:
        from single_call_native_fixture import NativeHost, stage_runtime_hooks
        stage_runtime_hooks(server, fault)
        host = NativeHost(pin, fault)
    try:
        for root in (RECEIPT_ENDPOINT.parents[1], ENDPOINT.parents[1],
                     Path("/run/ciq-agent-custody")):
            root.mkdir(mode=0o755)  # Never adopt an existing path.
            roots.append(root)
        for endpoint, uid in ((RECEIPT_ENDPOINT, 53003), (ENDPOINT, 53004)):
            endpoint.parent.mkdir(mode=0o755)
            os.chown(endpoint.parent, uid, uid)
        if native:
            lease_root = Path("/run/ciq-agent-host")
            lease_root.mkdir(mode=0o700)
            roots.append(lease_root)
            storage = Path("/var/lib/cashlessiq-agent")
            storage.mkdir(mode=0o755)
            roots.append(storage)
        directory.parent.mkdir(mode=0o700)
        os.chown(directory.parent, 53003, 53003)
        provision = subprocess.run((journal_python, "-I", "-B", "-c", f"""
from pathlib import Path
from ciq_api.agent_single_call_journal import SingleCallJournal,ReviewedCallPin
SingleCallJournal.provision(Path({str(directory)!r}),
    ReviewedCallPin.model_validate_json({pin.model_dump_json()!r}))
"""), cwd="/", stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
            env={"LANG": "C.UTF-8"}, user=53003, group=53003, extra_groups=[])
        if provision.returncode or provision.stdout or provision.stderr:
            # Only fixed public tags/source coordinates; never relay the pin,
            # SQL/credential material, arbitrary stderr or exception message.
            raw = provision.stderr[:8192].decode(errors="replace")
            tags = [name for name in ("PermissionError", "ModuleNotFoundError", "ValueError",
                                      "ImportError", "SyntaxError") if name in raw]
            sites = re.findall(r'/((?:agent_[a-z_]+|site|venv)\.py)\", line ([0-9]{1,5})', raw)
            raise AssertionError("fresh synthetic journal provisioning failed: "
                + str(provision.returncode) + ":" + ",".join(tags)
                + ":" + ",".join(name + ":" + line for name, line in sites[-4:]))
        with s.admin.connect() as db:
            database_oid = db.scalar(text(
                "SELECT oid FROM pg_database WHERE datname=current_database()"))
            login_oid = db.scalar(text("SELECT oid FROM pg_roles WHERE rolname=:name"),
                                  {"name": s.login})
            tables = ("mvp_event", "review_audit", "review_outbox", "analytics_event")
            before = [db.scalar(text(f'SELECT count(*) FROM "{table}"')) for table in tables]
        custody_plan = {
            "protocol": "ciq-single-call-custody-v1", "database": s.admin.url.database,
            "database_oid": database_oid + (fault == "database-identity"),
            "login": s.login, "login_oid": login_oid, "password": s.runtime.url.password,
            "pin": json.loads(pin.canonical()),
        }
        if native and fault not in ("authority-recovery", "authority-denied"):
            host.deliver_inputs(custody_plan, token)
            if fault == "inputs-replaced":
                # Same bytes/mode/UID still cannot replace the held original inode.
                IDENTITY.unlink()
                private(IDENTITY, token.encode(), 53004)
            if fault == "lease-replaced":
                lease_path = Path("/run/ciq-agent-host/single-call.lease")
                raw = lease_path.read_bytes()
                lease_path.unlink()
                private(lease_path, raw, 0)
        else:
            # The older non-native journey keeps its explicit dummy-file fixture.
            # Denied/recovery native hosts must not deliver any new private files.
            if not native:
                private(IDENTITY, token.encode(), 53004)
                private(PLAN, json.dumps({"protocol": "ciq-private-provider-v2",
                                         "pin": json.loads(pin.canonical())}).encode(), 53004)
                private(RECEIPT_ENDPOINT.parents[1] / "receipt.json", json.dumps({
                    "protocol": "ciq-single-call-receipt-v1", "pin": json.loads(pin.canonical()),
                }).encode(), 53003)
                private(Path("/run/ciq-agent-custody/single-call.json"),
                        json.dumps(custody_plan).encode(), 53002)
        if fault == "disabled-sql":
            with s.admin.begin() as db:
                db.execute(text(f'UPDATE "{s.schema}".authorization SET enabled=false'))
        coordinator = supervisor.SingleCallSupervisor(host)
        result = (host.run_session() if native and host.session is not None else coordinator.run())
        failure_site = (host.session.failure_site if native and host.session is not None
                        else coordinator.failure_site)
        diagnostic = ((host.diagnostic() if native else "runner order")
                      + ":coordinator:" + str(failure_site))
        assert result.cleanup_confirmed
        if native and host.session is not None:
            assert host.session._closed and all(owner._closed and owner._clean
                                                for owner in host._owners.values())
        else:
            assert all(host.quiescent(role) for role in supervisor.ROLES)
        assert result.outcome == ("published" if fault is None else "unavailable"), (
            "runner/SQL outcome mismatch (redacted): " + str(fault) + ": " + result.outcome
            + (": " + diagnostic if native else "")
        )
        if fault in HOST_FAULTS:
            expected_started = ([] if fault in ("authority-recovery", "authority-denied",
                                               "inputs-replaced", "lease-replaced")
                                else ["receipt"] if fault in (
                                    "authority-receipt", "recovery-receipt")
                                else ["receipt", "provider"] if fault in (
                                    "authority-provider", "allocation-ack", "inputs-allocation",
                                    "lease-unlocked", "runtime-writable", "recovery-provider")
                                else list(supervisor.ROLES))
            assert host.started == expected_started
            assert retained_status() == b"ready:20:0" and rows(s) == ("staged", 0)
            assert server.idle.wait(timeout=3)
            assert (server.connections, server.requests, server.handshake_failures) == (0, 0, 0)
            assert server.names == [] and server.errors == []
            with s.admin.connect() as db:
                assert [db.scalar(text(f'SELECT count(*) FROM "{table}"'))
                        for table in tables] == before
                assert db.scalar(text(
                    "SELECT version FROM review_case WHERE request_id='REQ-FAKE-0'")) == 0
                assert db.scalar(text("SELECT count(*) FROM agent_operation")) == 0
            # A fresh coordinator cannot reuse a recovered/revoked/uncertain
            # host, even if its external fixture authority later says fresh.
            host.authority.mode = "fresh"
            assert supervisor.SingleCallSupervisor(host).run() == (
                supervisor.SupervisionResult("unavailable", True))
            assert host.started == expected_started and server.connections == 0
            return
        assert host.started == list(supervisor.ROLES), (
            diagnostic)
        not_issued = fault in ("database-identity", "disabled-sql")
        no_response = fault in ("issue-ack", "tls-hostname", "tls-untrusted",
                                "truncated-response", "http-error")
        expected_phase = "ready" if not_issued else "issued" if no_response else "observed"
        expected_status = ("ready:20:0" if expected_phase == "ready"
                           else f"{expected_phase}:0:20").encode()
        assert retained_status() == expected_status
        connected = not not_issued and fault != "issue-ack"
        tls_failure = fault in ("tls-hostname", "tls-untrusted")
        expected_connections = int(connected)
        expected_requests = int(connected and not tls_failure)

        def assert_tls_counts():
            assert server.idle.wait(timeout=3), "synthetic TLS server did not settle"
            assert server.connections == expected_connections
            assert server.requests == expected_requests
            assert server.names == [pin.hostname] * expected_connections
            assert server.handshake_failures == int(tls_failure)
            assert not server.errors, "synthetic TLS exchange failed (redacted)"

        assert_tls_counts()
        expected_sql = ("published", 1) if fault is None else (
            ("staged", 0) if fault in ("database-identity", "disabled-sql")
            else ("checkpointed", 0))
        assert rows(s) == expected_sql
        with s.admin.connect() as db:
            after = [db.scalar(text(f'SELECT count(*) FROM "{table}"')) for table in tables]
            assert after == before
            assert db.scalar(text(
                "SELECT version FROM review_case WHERE request_id='REQ-FAKE-0'")) == 0
            assert db.scalar(text("SELECT count(*) FROM agent_operation")) == 0
            if fault is None:
                saved = db.execute(text(
                    f'SELECT candidate,observation FROM "{s.schema}".comparison')).one()
                assert saved.candidate["binding"] == snapshot.binding.model_dump(mode="json")
                assert saved.observation["response_sha256"] == hashlib.sha256(reply).hexdigest()
        # A new custody process with the same private plan cannot reconstruct
        # dispatch authority, including after either receipt acknowledgment loss.
        if native:
            # Borrow the still-owned originals; neither a new lease nor input
            # delivery can adopt these existing files. Consent stays synthetic.
            repeated_host = NativeHost(pin, inputs=host.inputs, lease=host.lease)
            try:
                repeated = supervisor.SingleCallSupervisor(repeated_host).run()
                assert repeated == supervisor.SupervisionResult("unavailable", True)
                assert all(repeated_host.quiescent(role) for role in supervisor.ROLES)
            finally:
                repeated_host.close()
        else:
            repeated = subprocess.run((sys.executable, "-I", "-B", "-c", codes["custody"]),
                cwd="/", stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
                env={"LANG": "C.UTF-8"}, extra_groups=[0, 777], start_new_session=True)
            assert repeated.returncode == 1 and repeated.stdout == b""
            assert repeated.stderr == b"single_call_custody_unavailable\n"
        assert rows(s) == expected_sql and retained_status() == expected_status
        assert_tls_counts()  # A fresh custody invocation causes no second TCP/POST.
    finally:
        try:
            if not native or host.session is None or not host.session._closed:
                for role in reversed(host.started):
                    host.stop(role)
        finally:
            try:
                if native:
                    host.close()
            finally:
                for root in reversed(roots):
                    shutil.rmtree(root)
