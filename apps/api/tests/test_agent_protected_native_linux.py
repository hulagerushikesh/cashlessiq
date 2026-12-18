"""Complete native journey in its original disposable systemd unit, CI only.

Real protected/session/role/START paths and actual captured receipt history;
Actual capsule issuer; synthetic credential backend/platform, conditional witness
and unrouted HTTPS endpoint. No live cloud credentials are minted.
The public runtime is prepared by the outer fixture before the unit starts.
"""

import os
import sys

import pytest

if not (sys.platform == "linux" and os.geteuid() == 0
        and os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("GITHUB_REPOSITORY") == "hulagerushikesh/cashlessiq"
        and os.environ.get("CIQ_PROTECTED_NATIVE_TEST") == "1"
        and os.environ.get("CIQ_HISTORY_BROKER_JOIN") == "1"):
    pytest.skip("original-unit protected native CI only", allow_module_level=True)

import hashlib
import inspect
import shutil
import subprocess
import time
from contextlib import ExitStack
from pathlib import Path
from time import monotonic
from uuid import uuid4

# The isolated unit intentionally omits cwd from Python's search path. Only this
# opted-in public CI fixture imports fixed repository harness helpers; production
# runners still use their installed isolated interpreter without this addition.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from pydantic import SecretStr
from single_call_fixtures import response_bytes
from single_call_native_fixture import (
    EXPECTED,
    admission_coordinates,
    record_allocation_expectations,
    runtime_review,
    stage_runtime_hooks,
)
from single_call_tls_fixture import SyntheticTLS
from sqlalchemy import text
from test_agent_controller_capture import controller_database as controller_database
from test_agent_controller_capture import engine as engine
from test_agent_controller_capture import scope as scope
from test_agent_controller_capture import setup as setup
from test_agent_history_connection_linux import tls as tls
from test_agent_history_witness_linux import witnessed as witnessed
from test_agent_single_call_authority_linux import authority as authority
from test_agent_single_call_history_store_linux import store as history_store
from test_agent_single_call_product_linux import installed as installed
from test_agent_single_call_product_linux import ready as ready
from test_agent_single_call_product_linux import recovery_operator as recovery_operator
from test_agent_single_call_product_linux import rows
from test_agent_single_call_product_linux import single_call_material as single_call_material
from test_agent_single_call_protected_session_linux import joined as joined

from ciq_api import agent_single_call_history_bridge as barrier
from ciq_api.agent_history_broker_launch import OwnedBrokerAcquisition
from ciq_api.agent_history_credentials import enrollment_digest
from ciq_api.agent_history_issuer import HistoryCredentialGrant, OwnedHistoryCredentialIssuer
from ciq_api.agent_single_call_allocator import SupervisedNativeAllocator
from ciq_api.agent_single_call_coordinator import SingleCallCoordinator, SingleCallSelection
from ciq_api.agent_single_call_history_files import capture_single_call_history
from ciq_api.agent_single_call_protected_session import ProtectedSingleCallSession
from ciq_api.agent_single_call_runner import SingleCallPlan
from ciq_api.agent_single_call_session import OwnedSingleCallSession
from ciq_api.agent_single_call_supervisor import ROLES, SupervisionResult

REAL_PREPARE = inspect.getattr_static(OwnedSingleCallSession, "prepare")
REAL_SELECTED = inspect.getattr_static(ProtectedSingleCallSession, "prepare_selected")
DIRECTORY = Path("/var/lib/cashlessiq-agent/single-call/retained")
ROOTS = (Path("/run/ciq-agent-single-call"), Path("/run/ciq-agent-provider"),
         Path("/run/ciq-agent-custody"), Path("/run/ciq-agent-host"),
         Path("/var/lib/cashlessiq-agent"))


@pytest.fixture
def store(tls, tmp_path, request):
    # Enable fixture TLS BEFORE the product fixture temporarily selects its
    # newly created product database. Both use the exact owned service only.
    yield from history_store.__wrapped__(tmp_path, request)


@pytest.mark.parametrize("installed", ["fixed-schema"], indirect=True)
@pytest.mark.parametrize("single_call_material", ["pinned"], indirect=True)
@pytest.mark.parametrize("store", ["product"], indirect=True)
def test_original_unit_native_journey_commits_history_before_dispatch_and_publication(
    joined, single_call_material, recovery_operator, tmp_path, monkeypatch,
):
    state, history = joined, joined.s
    clinical = recovery_operator.target
    snapshot, _, pin, body = single_call_material
    mode = os.environ["CIQ_PROTECTED_NATIVE_MODE"]
    assert mode in {"success", "outside", "issue-ack", "observe-ack", "allocation-ack"}
    started = monotonic()
    def progress(stage):
        print("PUBLIC: protected native phase: "+mode+":"+stage+":"
              +format(monotonic()-started, ".3f"), flush=True)
    progress("entered")
    assert history.pin == clinical.pin == pin
    # Undo ONLY the old joined fixture's local-session substitution. Every
    # protected, independent, local, host and native role method is now actual.
    monkeypatch.setattr(OwnedSingleCallSession, "prepare", REAL_PREPARE)
    expected = {"network": os.readlink("/proc/self/ns/net"), "groups": {}}
    allocate = SupervisedNativeAllocator.allocate
    def inspect_allocation(allocator, role, invocation):
        # Observe public kernel expectations, then execute the actual production
        # allocator unchanged. No fixture Popen, PID/reaper or success substitute.
        record_allocation_expectations(expected, role, invocation)
        answer = allocate(allocator, role, invocation)
        if mode == "allocation-ack" and role == "provider":
            raise OSError("DUMMY lost actual native allocation ACK")
        return answer
    monkeypatch.setattr(SupervisedNativeAllocator, "allocate", inspect_allocation)
    token = "DUMMY-protected-native-"+uuid4().hex
    response = response_bytes(snapshot, pin.operation_id)
    with ExitStack() as cleanup:
        for root in ROOTS:
            assert not root.exists() and not root.is_symlink()
            root.mkdir(mode=0o700 if root.name == "ciq-agent-host" else 0o755)
            root.chmod(0o700 if root.name == "ciq-agent-host" else 0o755)
            cleanup.callback(shutil.rmtree, root)
        for name, uid in (("ciq-agent-single-call", 53003), ("ciq-agent-provider", 53004)):
            ipc = Path("/run") / name / "ipc"
            ipc.mkdir(mode=0o755)
            ipc.chmod(0o755)
            os.chown(ipc, uid, uid)
        DIRECTORY.parent.mkdir(mode=0o700)
        os.chown(DIRECTORY.parent, 53003, 53003)
        # Explicit disposable enrollment, not runtime repair or issuer authority.
        code = ("from pathlib import Path\n"
            "from ciq_api.agent_single_call_journal import SingleCallJournal,ReviewedCallPin\n"
            f"SingleCallJournal.provision(Path({str(DIRECTORY)!r}),"
            f"ReviewedCallPin.model_validate_json({pin.model_dump_json()!r}))\n")
        result = subprocess.run(("/opt/cashlessiq-agent/python/tools/bin/python", "-I", "-B",
            "-c", code), cwd="/", env={"LANG": "C.UTF-8"}, user=53003, group=53003,
            extra_groups=[], stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
        assert result.returncode == 0 and not result.stdout and not result.stderr, (
            "protected native synthetic journal enrollment failed (redacted)")
        directory = os.open(DIRECTORY, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        cleanup.callback(os.close, directory)
        ready_record = capture_single_call_history(directory, owner_uid=53003, pin=pin).record
        assert ready_record == history.records[0]
        progress("journal")
        with clinical.admin.connect() as db:
            database_oid = db.scalar(text(
                "SELECT oid FROM pg_database WHERE datname=current_database()"))
            login_oid = db.scalar(text("SELECT oid FROM pg_roles WHERE rolname=:name"),
                                  {"name": clinical.login})
            tables = ("mvp_event", "review_audit", "review_outbox", "analytics_event")
            before = [db.scalar(text(f'SELECT count(*) FROM "{name}"')) for name in tables]
        custody = SingleCallPlan.model_validate({
            "protocol": "ciq-single-call-custody-v1", "database": clinical.admin.url.database,
            "database_oid": database_oid, "login": clinical.login, "login_oid": login_oid,
            "password": clinical.runtime.url.password, "pin": pin})
        servers = []
        def material(**channels):
            progress("material")
            state.material()
            state.channels = channels
            with history.admin.connect() as db:
                assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 1
            # The synthetic endpoint starts AFTER boundary/broker/claim, remains
            # in this original unit, and is not a production authority thread.
            server = cleanup.enter_context(SyntheticTLS(tmp_path, pin, body, response, token, None))
            servers.append(server)
            stage_runtime_hooks(server, None)
            review = runtime_review()
            progress("reviewed")
            return {"custody": custody, "token": SecretStr(token), **review,
                "journal_directory_fd": directory,
                "ready_sha256": hashlib.sha256(ready_record).hexdigest()}
        if mode in {"issue-ack", "observe-ack"}:
            send = barrier._send
            def lose_ack(connection, marker, value, end):
                if marker == barrier.RESPONSE and value.phase == (
                        "issued" if mode == "issue-ack" else "observed"):
                    raise OSError("DUMMY lost protected history ACK")
                return send(connection, marker, value, end)
            monkeypatch.setattr(barrier, "_send", lose_ack)
        elif mode == "outside":
            append = barrier.append_single_call_history
            def deny_outside(*args, **kwargs):
                history.witness.fault = "unavailable"
                return append(*args, **kwargs)
            monkeypatch.setattr(barrier, "append_single_call_history", deny_outside)
        prepared, coordinates, grants = [], [], []
        def backend(request):
            assert request.pin_sha256 == state.witness.pin_sha256
            assert request.enrollment_sha256 == enrollment_digest(state.profiles, state.witness)
            assert request.selected()['coordinator_pid'] == os.getpid()
            now = int(time.time())
            grants.append(request.sha256)
            return HistoryCredentialGrant(request.sha256, now, now+120,
                tuple(SecretStr(history.raw_engines[c].url.password)
                      for c in ('writer', 'recovery', 'host')),
                SecretStr('DUMMY-protected-witness-oauth'))
        def select(attempt):
            state.boundary = attempt
            return SingleCallSelection(pin, state.profiles, state.witness, state.ca, state.ca,
                                       backend, material, history.platform)
        def inspect_prepared(cls, selector):
            value = None
            try:
                value = REAL_SELECTED.__get__(None, cls)(selector)
                local = value._session._session
                allocator, issuer, broker = value._owned[1:4]
                assert type(allocator) is SupervisedNativeAllocator
                assert type(issuer) is OwnedHistoryCredentialIssuer
                assert type(broker) is OwnedBrokerAcquisition
                assert allocator._attempt is state.boundary and state.boundary.broker_retired()
                state.broker_retired = True
                assert EXPECTED.exists() is False  # No native allocation before run.
                prepared.append((value, local, allocator, issuer, broker))
                progress('prepared')
                progress('running')
                return value
            except BaseException as error:
                coordinates.append(admission_coordinates(error))
                if value is not None and not value._closed:
                    try:
                        value.close()
                    except BaseException as cleanup_error:
                        if (isinstance(error, Exception)
                                and not isinstance(cleanup_error, Exception)):
                            raise
                raise
        monkeypatch.setattr(ProtectedSingleCallSession, 'prepare_selected',
                            classmethod(inspect_prepared))
        coordinator = SingleCallCoordinator(select)
        owner, local = None, None
        try:
            progress('prepare')
            answer = coordinator.run()
            assert len(prepared) == 1, 'coordinator preparation failed: '+','.join(coordinates)
            owner, local, allocator, issuer, broker = prepared[0]
            host = local._host
            progress("finished")
            assert len(grants) == 1 and issuer._issue is issuer._admit is issuer._attempt is None
            assert broker._issue is None and coordinator._select is None
            assert all(value.collected_status is not None for value in host._owners.values())
            assert allocator._closed and allocator._attempt is None
            assert answer == (SupervisionResult("published", True) if mode == "success" else
                              SupervisionResult("quarantined", False) if mode == "outside" else
                              SupervisionResult("unavailable", True)), (
                "protected native outcome mismatch: "+mode+":"+answer.outcome+
                ":"+str(local.failure_site)+":"+",".join(
                    role+":"+str(value.collected_status) for role, value in host._owners.items()))
            assert state.broker_retired and state.boundary._closed and local._closed
            assert list(host._owners) == list(ROLES[:2] if mode == "allocation-ack" else ROLES)
            assert all(value._closed and value._clean for value in host._owners.values())
            assert not state.local.run.called and not state.local.close.called
            assert state.material.call_count == 1
            record = capture_single_call_history(directory, owner_uid=53003, pin=pin).record
            phase = barrier.recovery.retained_history(
                record, barrier.recovery.digest(record), pin).phase
            assert phase == ("observed" if mode in {"success", "observe-ack"} else
                             "ready" if mode == "allocation-ack" else "issued")
            with history.admin.connect() as db:
                records = db.execute(text("SELECT raw,sha256 FROM ciq_agent_history.record "
                                          "ORDER BY sequence")).all()
                assert len(records) == {"outside": 1, "allocation-ack": 1,
                                        "issue-ack": 2}.get(mode, 3)
                if mode != "outside":
                    assert records[-1] == (record.decode(), barrier.recovery.digest(record))
                assert db.scalar(text("SELECT count(*) FROM ciq_agent_history.host_claim")) == 1
            server = servers[0]
            assert server.idle.wait(timeout=3)
            calls = int(mode in {"success", "observe-ack"})
            assert server.connections == server.requests == calls
            assert server.names == [pin.hostname]*calls
            assert server.errors == [] and server.handshake_failures == 0
            assert rows(clinical) == (("published", 1) if mode == "success" else
                                     ("staged", 0) if mode == "allocation-ack" else
                                     ("checkpointed", 0))
            with clinical.admin.connect() as db:
                assert before == [db.scalar(text(f'SELECT count(*) FROM "{name}"'))
                                  for name in tables]
                assert db.scalar(text(
                    "SELECT version FROM review_case WHERE request_id='REQ-FAKE-0'")) == 0
                assert db.scalar(text("SELECT count(*) FROM agent_operation")) == 0
                if mode == "success":
                    observation = db.scalar(text(
                        "SELECT observation FROM ciq_agent_single_call.comparison"))
                    assert observation["response_sha256"] == hashlib.sha256(response).hexdigest()
            with pytest.raises(ValueError):
                owner.run()  # Same prepared owner cannot issue a second call.
            with pytest.raises(ValueError):
                coordinator.run()
            assert server.requests == calls
        finally:
            if owner is not None:
                owner.close()
            EXPECTED.unlink(missing_ok=True)
    print("PASS: complete protected native journey: "+mode)
