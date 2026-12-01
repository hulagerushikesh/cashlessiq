"""Disposable actual systemd + isolated relay exec + pidfd/SCM credentials/seals.

Public dummy capsules only. No cloud, provider, database, private enrollment or
production installer. Every created process stays under one original bounded
unit. The outer harness owns exclusive test-unit cleanup and checks final state.
"""

import fcntl
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep, time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "deploy/agent-controller/systemd/ciq-single-attempt.service.example"


def guard():
    if not (sys.platform == "linux" and os.getuid() == 0
            and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_REPOSITORY") == "hulagerushikesh/cashlessiq"
            and os.environ.get("CIQ_HISTORY_BROKER_TEST") == "1"):
        raise SystemExit("Broker acceptance requires disposable root CI")


def capsule(doc, *, sealed=True):
    fd = os.memfd_create("ciq-dummy-broker", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        raw = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
        os.fchmod(fd, 0o600)
        assert os.write(fd, raw) == len(raw)
        if sealed:
            fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW
                        | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
        return fd
    except BaseException:
        os.close(fd)
        raise


def exchange(attempt, mode):
    from ciq_api import agent_history_broker as broker
    from ciq_api.agent_history_credentials import SealedHistoryCredentials

    selected = broker.binding("a"*64, "b"*64, *attempt.broker_binding())
    server_selected = selected | ({"enrollment_sha256": "e"*64} if mode == "binding" else {})
    doc = {"protocol": "single-call-history-credentials-v1", "pin_sha256": "a"*64,
        "enrollment_sha256": "b"*64, "issued_at": int(time())-(10 if mode == "stale" else 0),
        "expires_at": int(time())+120,
        "passwords": {name: "DUMMY-only-broker-password-"+name
                      for name in ("writer", "recovery", "host")},
        "access_token": "DUMMY-only-broker-oauth-token",
        "activation": "disabled", "dispatch_allowed": False}
    client, server = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    for connection in (client, server):
        connection.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
    config, private = capsule(server_selected), capsule(doc, sealed=mode != "unsealed")
    source_identity = (os.fstat(private).st_dev, os.fstat(private).st_ino)
    process = imposter = None
    pidfd = impostor_fd = None
    try:
        # Actual executable's descriptor handoff; public numbers only. No shim.
        process = subprocess.Popen((sys.executable, "-I", "-B", "-m",
            "ciq_api.agent_history_broker_runner", "--fds",
            *map(str, (server.fileno(), config, private))),
            pass_fds=(server.fileno(), config, private), cwd="/", env={"LANG": "C.UTF-8"},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        pidfd = os.pidfd_open(process.pid)
        server.close()
        os.close(config)
        config = None
        os.close(private)
        private = None
        expected_pid, expected_fd = process.pid, pidfd
        if mode == "imposter":
            imposter = subprocess.Popen((sys.executable, "-I", "-B", "-c",
                "import time; time.sleep(30)"), cwd="/", env={"LANG": "C.UTF-8"},
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            impostor_fd = os.pidfd_open(imposter.pid)
            expected_pid, expected_fd = imposter.pid, impostor_fd
        delivered = False
        try:
            delivery = broker.BrokerDelivery(client, peer_pidfd=expected_fd, peer_pid=expected_pid)
            fd = delivery(attempt, "a"*64, "b"*64)
            delivered = True
            credentials = SealedHistoryCredentials.receive(fd, attempt=attempt,
                pin_sha256="a"*64, enrollment_sha256="b"*64)
            try:
                assert mode == "success"
                assert credentials.password("host") == doc["passwords"]["host"]
                assert credentials.access_token() == doc["access_token"]
            finally:
                credentials.close()
        except ValueError:
            assert mode != "success", "actual authenticated delivery failed"
        stdout, stderr = process.communicate(timeout=5)
        assert not stdout and stderr in (b"", b"single_call_history_broker_unavailable\n")
        assert process.returncode == (0 if mode in ("success", "stale") else 1)
        assert delivered == (mode in ("success", "stale"))
        # Failed validation must not leave SCM_RIGHTS descriptors in coordinator.
        for name in os.listdir("/proc/self/fd"):
            try:
                item = os.fstat(int(name))
            except OSError:
                continue
            assert (item.st_dev, item.st_ino) != source_identity
        assert attempt.check()
    finally:
        client.close()
        server.close()
        for process_owner, handle in ((imposter, impostor_fd), (process, pidfd)):
            if process_owner is not None and process_owner.poll() is None:
                signal.pidfd_send_signal(handle, signal.SIGKILL)
                process_owner.communicate(timeout=3)
            if handle is not None:
                os.close(handle)
        for fd in (config, private):
            if fd is not None:
                os.close(fd)


def owned_exchange(attempt, mode):
    from ciq_api.agent_history_broker_launch import OwnedBrokerAcquisition
    from ciq_api.agent_history_credentials import SealedHistoryCredentials

    identities, issued = [], []
    def issue(selected):
        issued.append(True)
        if mode == "cancel":
            raise KeyboardInterrupt()
        now = int(time())
        doc = {"protocol": "single-call-history-credentials-v1",
            "pin_sha256": selected["pin_sha256"],
            "enrollment_sha256": selected["enrollment_sha256"],
            "issued_at": now-(10 if mode == "stale" else 0), "expires_at": now+120,
            "passwords": {name: "DUMMY-owned-broker-password-"+name
                          for name in ("writer", "recovery", "host")},
            "access_token": "DUMMY-owned-broker-oauth-token", "activation": "disabled",
            "dispatch_allowed": False}
        source = capsule(doc, sealed=mode != "unsealed")
        identities.append((os.fstat(source).st_dev, os.fstat(source).st_ino))
        return source
    owner = OwnedBrokerAcquisition(issue)
    assert not issued  # Construction must not launch or issue before the boundary.
    delivered = False
    try:
        fd = owner(attempt, "a"*64, "b"*64)
        delivered = True
        # These proofs precede content consumption, SQL and any role START.
        assert attempt.broker_retired()
        assert Path(f"/proc/self/task/{os.getpid()}/children").read_bytes() == b""
        credentials = SealedHistoryCredentials.receive(fd, attempt=attempt,
            pin_sha256="a"*64, enrollment_sha256="b"*64)
        try:
            assert mode == "success"
            assert credentials.password("host") == "DUMMY-owned-broker-password-host"
        finally:
            credentials.close()
    except ValueError:
        assert mode not in ("success", "cancel"), "owned broker launch failed"
    except KeyboardInterrupt:
        assert mode == "cancel"
    assert delivered == (mode in ("success", "stale")) and len(issued) == 1
    try:
        owner(attempt, "a"*64, "b"*64)
    except ValueError:
        pass
    else:
        raise AssertionError("owned launch reused")
    owner.close()
    assert len(issued) == 1 and attempt.broker_retired()
    for name in os.listdir("/proc/self/fd"):
        try:
            item = os.fstat(int(name))
        except OSError:
            continue
        assert (item.st_dev, item.st_ino) not in identities


def inside(directory):
    from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
    attempt = OwnedSingleCallBoundary.acquire()
    try:
        for index, mode in enumerate(("success", "binding", "imposter", "stale", "unsealed")):
            exchange(attempt, mode)
            (directory / "progress").write_text(str(index+1))  # Public test count only.
        for index, mode in enumerate(("success", "stale", "unsealed", "cancel"), start=6):
            owned_exchange(attempt, mode)
            (directory / "progress").write_text(str(index))
        (directory / "result").write_text("9")
    finally:
        attempt.close()


def run(*args, check=True):
    result = subprocess.run(args, capture_output=True, timeout=8)
    if check and result.returncode:
        raise RuntimeError("Disposable broker test command failed")
    return result


def state(unit):
    result = run("/usr/bin/systemctl", "show", "--no-pager", "--all",
        "--property=ActiveState,SubState,MainPID,ControlGroup,Result,NRestarts", unit)
    return dict(line.split("=", 1) for line in result.stdout.decode().splitlines())


def main():
    guard()  # BEFORE any unit/files/process/descriptor creation.
    if len(sys.argv) == 3 and sys.argv[1] == "--inside":
        inside(Path(sys.argv[2]))
        return
    bridge = (sys.argv[1][len("--bridge-"):] if len(sys.argv) == 2
              and sys.argv[1].startswith("--bridge-") else None)
    assert bridge is None or bridge in {"success", "outside", "issue-ack", "observe-ack"}
    joined = sys.argv[1:] == ["--joined"] or bridge is not None
    assert len(sys.argv) == 1 or joined
    nonce = uuid4().hex
    unit = "ciq-single-attempt-"+nonce+".service"
    target = Path("/run/systemd/system") / unit
    directory = Path("/run/ciq-broker-test-"+nonce)
    path = Path("/sys/fs/cgroup/system.slice") / unit
    try:
        directory.mkdir(mode=0o700)
        command = f"{sys.executable} -I -B {Path(__file__).resolve()} --inside {directory}"
        extra = ""
        if joined:
            # Public disposable fixture coordinates only. Never accept a private
            # deployment endpoint, credential or arbitrary systemd environment.
            database = os.environ.get("TEST_DATABASE_URL")
            container = os.environ.get("CIQ_AGENT_RECOVERY_CONTAINER", "")
            assert database == ("postgresql+psycopg://postgres:"
                                "ciq-disposable-agent-ledger@127.0.0.1:5432/postgres")
            assert len(container) == 64 and all(c in "0123456789abcdef" for c in container)
            test = ("apps/api/tests/test_agent_single_call_protected_session_linux.py::"
                    "test_owned_broker_and_real_boundary_join_authenticated_history_before_material")
            if bridge is not None:
                test = ("apps/api/tests/test_agent_single_call_protected_session_linux.py::"
                        "test_receipt_barrier_commits_actual_journal_before_ack_under_original_unit")
            command = f"{sys.executable} -I -B -m pytest {ROOT / test} -s -W error"
            extra = ("CIQ_AGENT_CONTROLLER_TEST=1 CIQ_HISTORY_CREDENTIAL_TEST=1 "
                     "CIQ_HISTORY_BROKER_JOIN=1 CIQ_AGENT_RECOVERY_CONTAINER="+container+
                     " TEST_DATABASE_URL="+database)
            if bridge is not None:
                extra += " CIQ_HISTORY_BRIDGE_JOIN="+bridge
        content = SOURCE.read_text().replace(
            "ExecStart=/opt/cashlessiq-agent/approved-coordinator", "ExecStart="+command)
        content += ("\nEnvironment=GITHUB_ACTIONS=true "
                    "GITHUB_REPOSITORY=hulagerushikesh/cashlessiq "
                    "CIQ_HISTORY_BROKER_TEST=1 "+extra+"\n")
        if joined:
            # Only fixed diagnostic markers/counts from this dummy-data test.
            content += f"WorkingDirectory={ROOT}\nStandardOutput=file:{directory / 'result'}\n"
        with target.open("x") as stream:
            stream.write(content)
        run("/usr/bin/systemctl", "daemon-reload")
        run("/usr/bin/systemd-analyze", "verify", "--man=no", str(target))
        run("/usr/bin/systemctl", "start", "--no-block", unit)
        deadline = monotonic()+30
        while state(unit)["ActiveState"] not in ("inactive", "failed"):
            assert monotonic() < deadline, "broker test unit did not retire"
            sleep(.05)
        final = state(unit)
        progress_file = directory / "progress"
        progress = progress_file.read_text() if progress_file.exists() else "0"
        assert (directory / "result").exists(), "broker acceptance incomplete after "+progress
        result = (directory / "result").read_text()
        if joined:
            assert "1 passed" in result and "1 failed" not in result, result[-8000:]
            assert "PASS: original unit and owned broker" in result
        else:
            assert result == "9"
        assert final == {"ActiveState": "inactive", "SubState": "dead", "MainPID": "0",
                         "ControlGroup": "", "Result": "success", "NRestarts": "0"}
        assert not path.exists()
        if joined:
            if bridge is not None:
                print("PASS: original unit + owned broker + real receipt barrier + TLS/SCRAM: "
                      +bridge)
                print("SCOPE: synthetic issuer, conditional-store fixture, "
                      "direct test role staging; no clinical/provider journey")
            else:
                print("PASS: original unit + owned broker + sealed consumer + TLS/SCRAM + history")
                print("SCOPE: synthetic issuer, conditional-store fixture, "
                      "manually driven local records")
        else:
            print("PASS: 9 actual broker scenarios under original systemd boundary")
            print("PASS: owned lazy launch, runner FD handoff, reap before transfer, no reuse")
            print("PASS: same-unit pidfds, kernel sender credentials, "
                  "sealed FD cleanup, no restart")
    finally:
        if target.exists():
            run("/usr/bin/systemctl", "stop", unit, check=False)
            assert not path.exists()
            target.unlink()
            run("/usr/bin/systemctl", "reset-failed", unit, check=False)
            run("/usr/bin/systemctl", "daemon-reload")
        if directory.exists():
            shutil.rmtree(directory)
    assert not target.exists() and not directory.exists()


if __name__ == "__main__":
    main()
