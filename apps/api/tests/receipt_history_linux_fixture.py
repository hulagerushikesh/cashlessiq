"""Explicit disposable original-unit fixture; no native launcher/provider/issuer.

Real receipt runner, UIDs, SO_PEERCRED, pidfds, original role cgroup and history
writer. The custody child drives synthetic receipt commands, without clinical
SQL or HTTPS. Its direct Popen/cgroup staging is TEST ONLY, not a production gate.
"""

import os
import re
import shutil
import signal
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from time import monotonic, sleep

from sqlalchemy import text

from ciq_api import agent_single_call_history_bridge as bridge
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_single_call_history_files import capture_single_call_history
from ciq_api.agent_single_call_role import OwnedSingleCallRole
from ciq_api.agent_single_call_supervisor import SupervisionResult

ROOTS = (Path("/run/ciq-agent-single-call"), Path("/var/lib/cashlessiq-agent"))
JOURNAL = ROOTS[1] / "single-call/retained"


def fixture(state, monkeypatch, mode, cleanup):
    assert mode in {"success", "outside", "issue-ack", "observe-ack"}
    assert os.environ.get("CIQ_HISTORY_BROKER_JOIN") == "1"
    s = state.s
    for path in ROOTS:
        assert not path.exists() and not path.is_symlink()
    for path in ROOTS:
        path.mkdir(mode=0o755)
        path.chmod(0o755)  # Original unit's 0077 umask must not hide fixture ancestors.
        cleanup.callback(shutil.rmtree, path)
    ipc = ROOTS[0] / "ipc"
    ipc.mkdir(mode=0o755)
    ipc.chmod(0o755)
    os.chown(ipc, 53003, 53003)
    JOURNAL.parent.mkdir(mode=0o700)
    os.chown(JOURNAL.parent, 53003, 53003)
    # Explicit fixture enrollment BEFORE protected entry/broker/claim.
    # TEST ONLY: start the private CI interpreter as root, load public modules,
    # then irreversibly drop identities before any journal/IPC operation. The
    # cached interpreter is not traversable by fixture UIDs. Never chmod shared
    # caches; the native job separately accepts post-drop fixed-path exec.
    code = ("import os\nfrom pathlib import Path\n"
        "from ciq_api.agent_single_call_journal import SingleCallJournal,ReviewedCallPin\n"
        "os.setgroups([])\nos.setresgid(53003,53003,53003)\nos.setresuid(53003,53003,53003)\n"
        f"SingleCallJournal.provision(Path({str(JOURNAL)!r}),"
        f"ReviewedCallPin.model_validate_json({s.pin.model_dump_json()!r}))\n")
    result = subprocess.run((sys.executable, "-I", "-B", "-c", code), cwd="/",
        env={"LANG": "C.UTF-8"},
        stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    if result.returncode or result.stdout or result.stderr:
        raw = result.stderr[:8192].decode(errors="replace")
        tags = [name for name in ("PermissionError", "ModuleNotFoundError", "ValueError",
                                  "ImportError", "SyntaxError") if name in raw]
        sites = re.findall(r'/((?:agent_[a-z_]+)\.py)\", line ([0-9]{1,5})', raw)
        raise AssertionError("synthetic journal enrollment failed: "
            +str(result.returncode)+":"+",".join(tags)+":"
            +",".join(name+":"+line for name, line in sites[-4:]))
    directory = os.open(JOURNAL, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    cleanup.callback(os.close, directory)
    ready = capture_single_call_history(directory, owner_uid=53003, pin=s.pin).record
    assert ready == s.records[0]
    def material(**channels):
        state.material()
        state.channels = channels
        return {"journal_directory_fd": directory, "ready_sha256": bridge.recovery.digest(ready)}
    # Reuse the existing credential/connection setup, with actual barrier work
    # in place of its manually appended fictional records. Local session remains
    # a fixture, explicitly distinct from the full native clinical journey.
    state.material_factory = material
    state.directory = directory
    def prepare():
        # The original joined closure calls its own material; override the
        # factory argument at the protected entry, without replacing entry logic.
        from unittest.mock import Mock

        from ciq_api import agent_single_call_protected_session as entry
        return entry.ProtectedSingleCallSession.prepare(s.pin,
            history_profiles=state.profiles, witness_profile=state.witness,
            history_ca_pem=state.ca, witness_ca_pem=state.ca,
            acquire_credentials=state.acquire, material_factory=material,
            platform=s.platform, allocator=Mock())
    # Keep public diagnostics separate from credential/provider payloads.
    state.prepare = prepare
    state.local.run.side_effect = lambda: run(state, mode, monkeypatch)


def run(state, mode, monkeypatch):
    s, directory = state.s, state.directory
    local, receipt_role = None, OwnedSingleCallRole("receipt", attempt=state.boundary)
    children, pidfds = [], []
    denied = False
    try:
        local = bridge.OwnedReceiptHistoryBridge.prepare(s.pin,
            writer=state.channels["writer"], store_id=s.store_id, attempt=state.boundary,
            journal_directory_fd=directory, ready_sha256=bridge.recovery.digest(s.records[0]))
        receipt_role._group.prepare()
        # TEST ONLY direct cgroup staging; not evidence of the native START gate.
        receipt_role._authorized = True
        group = receipt_role._group.take_descriptor()
        plan = canonical_json({"protocol": "ciq-single-call-receipt-v2",
            "pin": s.pin.model_dump(mode="json"), "history": local.binding.model_dump(mode="json")})
        prefix = "import os,sys,resource\nresource.setrlimit(resource.RLIMIT_CORE,(0,0))\n"
        receipt = prefix + f'''
from ciq_api.agent_single_call_receipt_runner import serve,WitnessedReceiptPlan
fd=os.open('cgroup.procs',os.O_WRONLY,dir_fd={group})
assert os.write(fd,(str(os.getpid())+'\\n').encode())>0
os.close(fd)
os.close({group})
os.setgroups([])
os.setresgid(53003,53003,53003)
os.setresuid(53003,53003,53003)
serve(WitnessedReceiptPlan.model_validate_json({plan!r}))
'''
        custody = prefix + f'''
from ciq_api.agent_single_call_peer import SingleCallReceiptClient
from ciq_api.agent_single_call_journal import ReviewedCallPin,ReportedTokenUsage
os.setgroups([])
os.setresgid(53002,53002,53002)
os.setresuid(53002,53002,53002)
client=SingleCallReceiptClient(ReviewedCallPin.model_validate_json({s.pin.model_dump_json()!r}))
client.issue()
os.write(1,b'issue-ack\\n')
client.observe('d'*64,provider_run_id='DUMMY-receipt-bridge',
    usage=ReportedTokenUsage(input_tokens=2,output_tokens=3))
os.write(1,b'observe-ack\\n')
'''
        def spawn(code, descriptors=()):
            child = subprocess.Popen((sys.executable, "-I", "-B", "-c", code), cwd="/",
                env={"LANG": "C.UTF-8"}, pass_fds=descriptors, stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            children.append(child)
            pidfds.append(os.pidfd_open(child.pid, 0))
            return child
        receipt = spawn(receipt, (group,))
        assert receipt.stdout.readline() == b"single_call_receipt_ready\n"
        if mode == "outside":
            s.witness.fault = "unavailable"
        if mode in {"issue-ack", "observe-ack"}:
            original = bridge._send
            def send(connection, marker, value, end):
                if marker == bridge.RESPONSE and value.phase == (
                        "issued" if mode == "issue-ack" else "observed"):
                    raise OSError("DUMMY lost independent-history ACK")
                return original(connection, marker, value, end)
            monkeypatch.setattr(bridge, "_send", send)
        custody = spawn(custody)
        end = monotonic()+6
        while receipt.poll() is None or custody.poll() is None:
            assert monotonic() < end, "receipt history fixture did not retire"
            if not denied:
                try:
                    local.poll(receipt_role)
                except ValueError:
                    denied = True
            sleep(.005)
        output, _ = custody.communicate(timeout=1)
        receipt.communicate(timeout=1)
        expected = {"success": b"issue-ack\nobserve-ack\n", "outside": b"",
                    "issue-ack": b"", "observe-ack": b"issue-ack\n"}[mode]
        assert output == expected
        assert (receipt.returncode == custody.returncode == 0) == (mode == "success")
        assert denied == (mode != "success")
        record = capture_single_call_history(directory, owner_uid=53003, pin=s.pin).record
        phase = bridge.recovery.retained_history(record, bridge.recovery.digest(record),
                                                 s.pin).phase
        assert phase == ("observed" if mode in {"success", "observe-ack"} else "issued")
        with s.admin.begin() as db:
            records = db.execute(text("SELECT sequence,raw,sha256 "
                "FROM ciq_agent_history.record ORDER BY sequence")).all()
        assert len(records) == {"outside": 1, "issue-ack": 2}.get(mode, 3)
        if mode != "outside":
            assert records[-1][1].encode() == record
            assert records[-1][2] == bridge.recovery.digest(record)
        state.bridge_records = len(records)
        return SupervisionResult("published" if mode == "success" else "unavailable", True)
    finally:
        # Original unit remains the independent backstop around ALL fixture
        # children. Emergency cleanup uses ONLY originally retained pidfds.
        with ExitStack() as close:
            if local is not None:
                close.callback(local.close)
            close.callback(state.local.close)
            for fd in pidfds:
                close.callback(os.close, fd)
            for child, fd in zip(children, pidfds, strict=True):
                if child.poll() is None:
                    signal.pidfd_send_signal(fd, signal.SIGKILL)
                    child.communicate(timeout=2)
                for stream in (child.stdout, child.stderr):
                    if stream is not None:
                        close.callback(stream.close)
            assert receipt_role._group.stop() and receipt_role._group.quiescent()
            group_path = Path("/proc/self/fd") / str(receipt_role._group._group)
            original_path = Path(os.readlink(group_path))
            receipt_role._group.close()
            original_path.rmdir()  # Fixture only, after original child collection/emptiness.
