"""Test-only native allocation for the explicit unrouted root CI journey.

The shared PreparedSingleCallHost owns coordination; admission is synthetic,
installation uses CI dependencies/mutable test hooks, and allocator syscalls lack
production external supervision. This fixture is not a production host entry.
The reviewed ELF and original role owners are unchanged.
"""

import fcntl
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from pydantic import SecretStr
from scripts.test_agent_single_call_cgroup import emergency_cleanup
from scripts.test_agent_single_call_runtime import mount

from ciq_api import agent_runtime_inventory as inventory
from ciq_api.agent_single_call_host import PreparedSingleCallHost
from ciq_api.agent_single_call_lease import OwnedSingleCallHostLease
from ciq_api.agent_single_call_runner import SingleCallPlan
from ciq_api.agent_single_call_session import OwnedSingleCallSession

RUNTIME = Path("/opt/cashlessiq-agent")
EXPECTED = Path("/run/ciq-native-fixture/expected.json")


def library():
    return next((RUNTIME / "venv/lib").glob("python*/site-packages"))


def prepare_runtime(root, payload):
    """Guarded caller only; fresh public fixture runtime, no real credentials."""
    # The guarded harness owns a fresh dedicated tmpfs and private mount namespace.
    assert RUNTIME.is_dir() and not list(RUNTIME.iterdir())
    # Never require a role UID to traverse the runner user's private checkout or
    # interpreter cache. Copy only public CI runtime/dependencies into owned /opt;
    # no permissions on the runner user's source/cache are changed.
    shutil.copytree(sys.base_prefix, RUNTIME / "python",
                    ignore=shutil.ignore_patterns("__pycache__", "site-packages", "*.a"))
    dependency = next(Path(sys.prefix).glob("lib/python*/site-packages"))
    dependencies = RUNTIME / "python/dependencies"
    shutil.copytree(dependency, dependencies,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pth"))
    shutil.copytree(root / "apps/api/src/ciq_api", dependencies / "ciq_api",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    python = RUNTIME / "python" / Path(sys._base_executable).relative_to(sys.base_prefix)
    for name in ("venv", "python/tools"):
        subprocess.run((str(python), "-m", "venv", "--without-pip", str(RUNTIME / name)),
                       check=True, capture_output=True, timeout=15)
        lib = next((RUNTIME / name / "lib").glob("python*/site-packages"))
        (lib / "dependencies.pth").write_text(str(dependencies) + "\n")
    for name in ("approved-coordinator", "approved-credential-source"):
        shutil.copyfile(root / "deploy/agent-controller/launchers" / name, RUNTIME / name)
        (RUNTIME / name).chmod(0o555)
    lib = library()
    shutil.copytree(root / "apps/api/src/ciq_api", lib / "ciq_api",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    for parent, directories, files in os.walk(RUNTIME):
        for path in (Path(parent), *(Path(parent) / name for name in directories + files)):
            if not path.is_symlink():
                path.chmod(0o755 if path.is_dir() else 0o644 | (path.stat().st_mode & 0o111))
    # Assert the kernel boundary before BOTH the privileged identity entry and
    # the unprivileged actual role/worker modules. Failure emits no diagnostics.
    (lib / "sitecustomize.py").write_text('''
import os
stage=0
try:
    import json
    from pathlib import Path
    expected=json.loads(Path('/run/ciq-native-fixture/expected.json').read_text())
    stage=1
    group=Path('/proc/self/cgroup').read_text().strip()
    role=next(role for role,name in expected['groups'].items()
              if group=='0::/system.slice/'+name)
    uid={'custody':53002,'receipt':53003,'provider':53004}[role]
    stage=2
    assert os.geteuid() in (0,uid)
    stage=3
    assert (os.readlink('/proc/self/ns/net')!=expected['network'])==(role=='receipt')
    stage=4
    assert all(os.statvfs(path).f_flag & os.ST_RDONLY for path in
               ('/','/tmp','/opt/cashlessiq-agent','/sys/fs/cgroup'))
    stage=5
    for path in ('/run/ciq-agent-single-call/ipc',
                 '/var/lib/cashlessiq-agent/single-call/retained',
                 '/run/ciq-agent-provider/ipc'):
        writable=(role=='receipt' and 'ciq-agent-provider' not in path
                  or role=='provider' and 'ciq-agent-provider' in path)
        try:
            flags=os.statvfs(path).f_flag
        except PermissionError:
            # Another role's private history ancestor is intentionally not
            # traversable after UID loss. Root checked its mount before drop.
            assert not writable and os.geteuid()!=0
        else:
            assert bool(flags & os.ST_RDONLY) != writable
    stage=6
    assert all(int(fd)<3 or not Path('/proc/self/fd/'+fd).exists()
               for fd in os.listdir('/proc/self/fd'))
except BaseException:
    os._exit(110+stage)  # Fixed public checkpoint only; no private exception text.
''')
    native = RUNTIME / "native"
    native.mkdir(mode=0o700)
    with (native / "single-call-launch").open("xb") as stream:
        stream.write(payload)
    (native / "single-call-launch").chmod(0o500)
    (RUNTIME / "agent-install.json").write_text('{"activation":"disabled","fixture":true}\n')


def stage_runtime_hooks(server, fault):
    # Only between fully retired test sessions. This is synthetic fixture setup,
    # never a production provisioning/remount operation or a repair after denial.
    mount("-o", "remount,rw,nosuid,nodev", RUNTIME)
    package = library() / "ciq_api"
    source = Path(__file__).resolve().parents[1] / "src/ciq_api"
    # Fixed entry/module selectors and original main() remain unchanged. Only
    # this invocation's public trust root/DNS tripwire and ACK faults are added.
    (package / "agent_https_worker.py").write_text(
        server.worker_prelude() + (source / "agent_https_worker.py").read_text())
    receipt = ""
    if fault in ("issue-ack", "observe-ack"):
        receipt = f'''
from ciq_api import agent_single_call_peer as peer
original=peer._send
responses=0
def send(connection,marker,value,end):
    global responses
    if marker==peer._RESPONSE:
        responses+=1
        if responses=={1 if fault == 'issue-ack' else 2}:
            raise OSError('DUMMY lost retained ACK')
    return original(connection,marker,value,end)
peer._send=send
'''
    (package / "agent_single_call_receipt_runner.py").write_text(
        receipt + (source / "agent_single_call_receipt_runner.py").read_text())
    mount("-o", "remount,ro,nosuid,nodev", RUNTIME)


def runtime_review():
    """Public fixture scan, NOT independently authenticated release provenance."""
    descriptor = os.open(RUNTIME, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        entries = inventory.inventory(descriptor, RUNTIME)
    finally:
        os.close(descriptor)
    values = {"revision": os.environ["CIQ_AGENT_NATIVE_REVISION"],
              "native_manifest_sha256": os.environ["CIQ_AGENT_NATIVE_MANIFEST_SHA256"],
              "wheel_manifest_sha256": "b" * 64}
    raw = json.dumps({"schema": "agent-installed-runtime-v1", **values,
                      "activation": "disabled", "scope": sorted(inventory.ROOTS),
                      "entries": entries}, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    return {**values, "record": raw, "record_sha256": hashlib.sha256(raw).hexdigest()}


def admission_coordinates(error):
    """Bounded public coordinates only, never private exception text or locals."""
    allowed = {"agent_runtime_inventory.py", "agent_history_issuer.py",
               "agent_history_credentials.py", "agent_history_broker_launch.py",
               *("agent_single_call_" + name + ".py"
               for name in ("session", "runtime", "lease", "inputs", "host",
                            "coordinator", "protected_session", "independent_session",
                            "history_bridge"))}
    points, seen = [], set()
    for _ in range(8):
        if error is None or id(error) in seen:
            break
        seen.add(id(error))
        trace = error.__traceback__
        for _ in range(32):
            if trace is None:
                break
            name = Path(trace.tb_frame.f_code.co_filename).name
            if name in allowed and 0 < trace.tb_lineno < 100_000:
                points.append(name + ":" + str(trace.tb_lineno))
            trace = trace.tb_next
        error = error.__context__
    return ",".join(points[-8:])


class FixtureAuthority:
    """Synthetic fresh/recovery/revoked state; no real admission or consent."""

    def __init__(self, pin, fault):
        self.pin = pin
        self.mode = ("recovery" if fault == "authority-recovery"
                     else "denied" if fault == "authority-denied" else "fresh")

    def admit(self, pin):
        assert pin == self.pin
        return self.mode


def record_allocation_expectations(expected, role, invocation):
    """Public kernel assertions only; never launch, admit or alter an outcome."""
    # Derive the public cgroup name from the already-owned handoff FD. No
    # component is allowed to replace the production owner or gate methods.
    # Preserve an enclosing original unit when this fixture is composed with
    # ProtectedSingleCallSession. Basename-only checks fit the old standalone
    # job but incorrectly reject /system.slice/<unit>/<original role>.
    group = str(Path(os.readlink("/proc/self/fd/" + str(invocation.pass_fds[0])))
                .relative_to("/sys/fs/cgroup/system.slice"))
    expected["groups"][role] = group
    EXPECTED.write_text(json.dumps(expected))
    # Only public fixture assertions live here. The original enclosing unit
    # uses UMask=0077; every post-drop role must still read these assertions.
    EXPECTED.chmod(0o644)


class FixtureAllocator:
    """Unbounded test Popen only; the shared host retains original cleanup."""

    def __init__(self, host, fault):
        self.host, self.fault = host, fault

    def allocate(self, role, invocation):
        host = self.host
        record_allocation_expectations(host.expected, role, invocation)
        host.processes[role] = subprocess.Popen(
            invocation.argv, stdin=subprocess.DEVNULL,
            stdout=invocation.stdout, stderr=invocation.stderr,
            cwd="/", env={"LANG": "C.UTF-8"}, pass_fds=invocation.pass_fds,
            start_new_session=True,
        )
        if self.fault == "authority-" + role:
            host.authority.mode = "denied"  # Allocated waiter must never receive START.
        if self.fault == "recovery-" + role:
            host.authority.mode = "recovery"  # Matching local runtime cannot override recovery.
        if self.fault == "runtime-writable" and role == "provider":
            mount("-o", "remount,rw,nosuid,nodev", RUNTIME)
        if self.fault == "inputs-allocation" and role == "provider":
            Path("/run/ciq-agent-provider/plan.json").chmod(0o640)
        if self.fault == "lease-unlocked" and role == "provider":
            fcntl.flock(host.lease._fd, fcntl.LOCK_UN)
        if self.fault == "allocation-ack" and role == "provider":
            raise OSError("DUMMY lost allocation ACK")
        return True


class NativeHost(PreparedSingleCallHost):
    """Shared host logic with explicitly synthetic authority/test allocation."""

    def __init__(self, pin, fault=None, *, inputs=None, lease=None):
        self.processes = {}
        self.expected = {"network": os.readlink("/proc/self/ns/net"), "groups": {}}
        self.authority = FixtureAuthority(pin, fault)
        self.inputs, self.owns_inputs = inputs, False
        self.lease, self.owns_lease = lease, False
        self.session = None
        super().__init__(pin, inputs or self.authority, FixtureAllocator(self, fault))

    def deliver_inputs(self, custody, token):
        assert self.inputs is None and self.lease is None and not self.started
        try:
            self.session = OwnedSingleCallSession.prepare(
                self._pin, self.authority, FixtureAllocator(self, self.fault),
                custody=SingleCallPlan.model_validate_json(json.dumps(custody)),
                token=SecretStr(token), **runtime_review())
        except Exception as error:
            raise AssertionError("native runtime admission coordinates: "
                                 + admission_coordinates(error)) from None
        _runtime, self.lease, self.inputs, prepared = self.session._owned
        self._owners = prepared._owners  # Diagnostic/emergency cleanup only, not launch ownership.
        self._authority = self.inputs
        # Even another otherwise fresh coordinator cannot acquire this gate.
        try:
            competing = OwnedSingleCallHostLease.acquire(self._pin, self.authority)
        except ValueError:
            pass
        else:
            competing.close()
            raise AssertionError("competing original host lease accepted")
        assert self.lease.admit(self._pin) == "fresh"

    @property
    def fault(self):
        return self._allocator.fault

    def run_session(self):
        assert self.session is not None
        return self.session.run()

    @property
    def started(self):
        return list(self._owners)

    def diagnostic(self):
        return ",".join(role + ":" + str(owner.collected_status) + ":"
                        + "".join(str(int(getattr(owner, flag))) for flag in (
                            "_prepared", "_offered", "_finished", "_confirmed", "_authorized",
                            "_failed", "_stopping", "_clean"))
                        for role, owner in self._owners.items())

    def stop(self, role):
        if self.session is not None and self.session._closed:
            raise AssertionError("closed original handles cannot provide a new stop confirmation")
        clean = super().stop(role)
        owner = self._owners.get(role)
        if owner is not None and owner.collected_status is not None and role in self.processes:
            # Original product pidfd already reaped this waiter. Prevent fixture
            # Popen from issuing another wait by PID during destruction.
            self.processes[role].returncode = owner.collected_status.exit_code
        return clean

    def close(self):
        try:
            if self.session is None:
                assert super().close(), "shared host original cleanup unconfirmed"
            elif not self.session._closed:
                assert self.session.close(), "assembled host original cleanup unconfirmed"
            for role, owner in self._owners.items():
                if owner.collected_status is not None and role in self.processes:
                    self.processes[role].returncode = owner.collected_status.exit_code
        finally:
            # Independent fixture teardown only, AFTER checking product cleanup.
            # Every path is attempted, even if an earlier emergency cleanup fails.
            from contextlib import ExitStack
            with ExitStack() as cleanup:
                if self.owns_lease:
                    cleanup.callback(self.lease.close)  # Last, after all original/input releases.
                if self.owns_inputs:
                    cleanup.callback(self.inputs.close)
                for role, owner in self._owners.items():
                    if owner._group._created:
                        cleanup.callback(emergency_cleanup,
                            Path("/sys/fs/cgroup/system.slice") / owner._group.name,
                            self.processes.get(role))
