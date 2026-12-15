"""Disposable root CI only: native three-role/SQL/retained-history/TLS journey.

The database has no external network, host data mounts or published ports. Only
the guarded test child joins its fresh network namespace. No production host
adapter, credential, provider, installed service or deployment is exercised.
"""

import grp
import json
import os
import pwd
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from scripts.test_agent_receipt_peer import docker, summary
from scripts.test_agent_single_call_cgroup import guard, prepare_controllers
from scripts.test_agent_single_call_launch import prepare_network, reviewed_binary
from scripts.test_agent_single_call_runtime import mount, protect_fixture_opt, unmount

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path("/opt/cashlessiq-agent")
PRIVATE = (Path("/run/ciq-agent-single-call"), Path("/run/ciq-agent-provider"),
           Path("/run/ciq-agent-custody"), Path("/run/ciq-agent-host"),
           Path("/var/lib/cashlessiq-agent"), Path("/run/ciq-native-fixture"))
EXPECTED = "postgresql+psycopg://postgres:ciq-disposable-agent-ledger@127.0.0.1:5432/postgres"


def admission():
    guard()
    if (os.environ.get("CIQ_AGENT_NATIVE_JOURNEY_TEST") != "1"
        or os.environ.get("TEST_DATABASE_URL") != EXPECTED):
        raise SystemExit("Native journey requires the exact opted-in synthetic database")
    if any(path.exists() or path.is_symlink() for path in (RUNTIME, *PRIVATE)):
        raise SystemExit("Native journey refuses occupied runtime/private paths")
    for uid in (53003, 53004):
        for lookup in (pwd.getpwuid, grp.getgrgid):
            try:
                lookup(uid)
            except KeyError:
                continue
            raise SystemExit("Native journey refuses occupied dummy identities")
    return reviewed_binary()  # Independent upstream build identity BEFORE mutation.


def interrupted(_signum, _frame):
    raise SystemExit("Interrupted; retiring owned native journey fixture")


def inside(payload, *, protected=False):
    assert os.readlink("/proc/self/ns/mnt") != os.environ["CIQ_NATIVE_PARENT_MOUNT_NS"]
    prepare_network()  # Refuses original host view, external interfaces/routes.
    prepare_controllers()
    sys.path.insert(0, str(ROOT / "apps/api/tests"))
    import pytest
    from single_call_native_fixture import prepare_runtime
    with ExitStack() as cleanup:
        protect_fixture_opt(cleanup, Path(os.environ["CIQ_FIXTURE_OPT_ALIAS_ROOT"]))
        RUNTIME.mkdir(mode=0o755)
        cleanup.callback(RUNTIME.rmdir)
        mount("-t", "tmpfs", "-o", "size=512m,mode=755,nosuid,nodev",
              "ciq-native-runtime", RUNTIME)
        cleanup.callback(unmount, RUNTIME)
        fixture = Path("/run/ciq-native-fixture")
        fixture.mkdir(mode=0o755)
        cleanup.callback(shutil.rmtree, fixture)
        prepare_runtime(ROOT, payload)
        # pytest's own output/failures are retained only in captured disposable
        # CI logs. The parent emits fixed summaries, never private plans/SQL.
        if protected:
            from scripts.test_agent_protected_native import run_original_unit
            run_original_unit()
            code = 0
        else:
            code = pytest.main(["-x", "--tb=short", "-p", "no:cacheprovider",
                                "apps/api/tests/test_agent_single_call_journey_linux.py"])
        if code:
            raise SystemExit(1)
        assert not any(path.exists() or path.is_symlink() for path in PRIVATE if path != fixture)
        assert not list(Path("/sys/fs/cgroup/system.slice").glob("ciq-single-call-*-*"))
        print("PASS: native three-role SQL/history/TLS journey and original-handle cleanup")
    assert not RUNTIME.exists() and not fixture.exists()
    print("PASS: invocation-owned public fixture runtime removed")


def main(*, protected=False):
    payload = admission()
    signal.signal(signal.SIGTERM, interrupted)
    if sys.argv[1:] == ["--inside"]:
        inside(payload, protected=protected)
        return
    if sys.argv[1:]:
        raise SystemExit("Native journey accepts no operator selectors")
    identifier, child, alias = None, None, None
    try:
        docker("pull", "postgres:17-bookworm", timeout=120)
        identifier = docker(
            "create", "--name", "ciq-native-journey-" + uuid4().hex[:16],
            "--network", "none", "--read-only", "--cap-drop", "ALL",
            *(v for cap in ("SETUID", "SETGID", "CHOWN", "DAC_OVERRIDE", "FOWNER")
              for v in ("--cap-add", cap)),
            "--security-opt", "no-new-privileges", "--memory", "512m",
            "--memory-swap", "512m", "--cpus", "1", "--pids-limit", "64",
            "--tmpfs", "/var/lib/postgresql/data:rw,nosuid,nodev,noexec,size=192m,mode=755",
            "--tmpfs", "/var/run/postgresql:rw,nosuid,nodev,noexec,size=4m,mode=777",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=16m,mode=1777",
            "--env", "POSTGRES_PASSWORD=ciq-disposable-agent-ledger",
            "--env", "POSTGRES_INITDB_ARGS=--auth-host=scram-sha-256",
            "--env", "PGDATA=/var/lib/postgresql/data", "postgres:17-bookworm",
            "-c", "listen_addresses=127.0.0.1",
        ).stdout.decode().strip()
        config = json.loads(docker("inspect", identifier).stdout)[0]
        host = config["HostConfig"]
        assert host["NetworkMode"] == "none" and not host["PortBindings"] and not host["Binds"]
        assert host["ReadonlyRootfs"] and not host["Privileged"]
        assert host["PidMode"] != "host" and host["IpcMode"] != "host"
        assert {c.removeprefix("CAP_") for c in host["CapDrop"]} == {"ALL"}
        assert {c.removeprefix("CAP_") for c in host["CapAdd"]} == {
            "SETUID", "SETGID", "CHOWN", "DAC_OVERRIDE", "FOWNER"}
        assert "no-new-privileges" in host["SecurityOpt"]
        assert all(m["Type"] == "tmpfs" for m in config["Mounts"])
        assert set(host["Tmpfs"]) == {
            "/var/lib/postgresql/data", "/var/run/postgresql", "/tmp"}
        assert host["Memory"] == host["MemorySwap"] == 512 * 1024 * 1024
        assert host["NanoCpus"] == 1_000_000_000 and host["PidsLimit"] == 64
        docker("start", identifier)
        end = monotonic() + 35
        while docker("exec", identifier, "pg_isready", "-h", "127.0.0.1", "-U", "postgres",
                     check=False).returncode:
            assert monotonic() < end, "native journey database readiness timed out"
            sleep(0.2)
        state = json.loads(docker("inspect", identifier).stdout)[0]["State"]
        assert state["Running"] and not state["OOMKilled"] and state["Pid"] > 0
        alias = tempfile.TemporaryDirectory(prefix="ciq-native-opt-")
        child = subprocess.Popen(("nsenter", "--net=/proc/" + str(state["Pid"]) + "/ns/net",
                                  "unshare", "--mount", "--propagation", "private",
                                  sys.executable, "-m", ("scripts.test_agent_protected_native"
                                      if protected else "scripts.test_agent_native_journey"),
                                  "--inside"), cwd=ROOT, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 env={**os.environ, "CIQ_FIXTURE_OPT_ALIAS_ROOT": alias.name,
                                      "CIQ_AGENT_RECOVERY_CONTAINER": identifier,
                                      "CIQ_NATIVE_PARENT_MOUNT_NS":
                                      os.readlink("/proc/self/ns/mnt")})
        try:
            output, _ = child.communicate(timeout=240 if protected else 180)
        except subprocess.TimeoutExpired:
            child.terminate()  # Allow guarded test finally/fixtures to retire originals.
            output, _ = child.communicate(timeout=15)
            summary(output)
            raise RuntimeError("Native joined journey deadline exceeded") from None
        passed = summary(output)
        for line in output.decode(errors="replace").splitlines():
            if line.startswith("PASS: native three-role") or line == (
                "PASS: invocation-owned public fixture runtime removed") or (
                    protected and line.startswith(("PASS: protected native", "SCOPE:",
                                                    "PUBLIC: protected native"))):
                print(line)
        protected_passes = sum(line.startswith("PASS: protected native original-unit acceptance:")
                               for line in output.decode(errors="replace").splitlines())
        if (child.returncode or (protected and protected_passes != 5)
                or (not protected and passed != 24)):
            raise RuntimeError("Native joined journey acceptance failed")
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            child.communicate(timeout=15)
        if alias is not None:
            # Only the parent's unmounted view, after private child exit. Never
            # recursively clean a tool bind inside the child's mount namespace.
            alias.cleanup()
        if identifier:
            docker("rm", "-f", identifier)
            assert not docker("ps", "-aq", "--no-trunc", "--filter", "id=" + identifier).stdout
            print("PASS: invocation-owned network-none database and tmpfs removed")


if __name__ == "__main__":
    main()
