"""Test-only native allocation for the explicit unrouted root CI journey.

Not a production PreparedHost: check() is synthetic authority, installation uses
CI dependencies and mutable test hooks, and allocator syscalls lack production
external supervision. The reviewed ELF and original role owners are unchanged.
"""

import json
import os
import shutil
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from time import monotonic, sleep

from scripts.test_agent_single_call_cgroup import emergency_cleanup

from ciq_api.agent_single_call_role import OwnedSingleCallRole
from ciq_api.agent_single_call_supervisor import Observation

RUNTIME = Path("/opt/cashlessiq-agent")
EXPECTED = RUNTIME / "expected.json"


def library():
    return next((RUNTIME / "venv/lib").glob("python*/site-packages"))


def prepare_runtime(root, payload):
    """Guarded caller only; fresh public fixture runtime, no real credentials."""
    RUNTIME.mkdir(mode=0o755)  # Refuse reuse/adoption.
    # Never require a role UID to traverse the runner user's private checkout or
    # interpreter cache. Copy only public CI runtime/dependencies into owned /opt;
    # no permissions on the runner user's source/cache are changed.
    shutil.copytree(sys.base_prefix, RUNTIME / "python",
                    ignore=shutil.ignore_patterns("__pycache__", "site-packages"))
    dependency = next(Path(sys.prefix).glob("lib/python*/site-packages"))
    shutil.copytree(dependency, RUNTIME / "dependencies",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pth"))
    shutil.copytree(root / "apps/api/src/ciq_api", RUNTIME / "dependencies/ciq_api",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    python = RUNTIME / "python" / Path(sys._base_executable).relative_to(sys.base_prefix)
    for name in ("venv", "tools"):
        subprocess.run((str(python), "-m", "venv", "--without-pip", str(RUNTIME / name)),
                       check=True, capture_output=True, timeout=15)
        lib = next((RUNTIME / name / "lib").glob("python*/site-packages"))
        (lib / "dependencies.pth").write_text(str(RUNTIME / "dependencies") + "\n")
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
    expected=json.loads(Path('/opt/cashlessiq-agent/expected.json').read_text())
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


def stage_runtime_hooks(server, fault):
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


class NativeHost:
    """Synthetic authority; actual original cgroups, pidfds, gates and output."""

    def __init__(self, pin):
        self.pin, self.started, self.owners, self.processes = pin, [], {}, {}
        self.expected = {"network": os.readlink("/proc/self/ns/net"), "groups": {}}

    def check(self):
        return True  # NEVER represents current owner consent or installed admission.

    def diagnostic(self):
        return ",".join(role + ":" + str(self.owners[role].collected_status)
                        for role in self.started)

    def quiescent(self, role):
        return role not in self.owners or self.owners[role]._group.quiescent()

    def start(self, role):
        owner = OwnedSingleCallRole(role, provider_pin=self.pin if role == "provider" else None)
        self.owners[role] = owner  # Retain ownership BEFORE any preparation/allocation.
        self.started.append(role)
        owner.prepare()
        self.expected["groups"][role] = owner._group.name
        EXPECTED.write_text(json.dumps(self.expected))
        invocation = owner.offer()
        confirmed = False
        try:
            self.processes[role] = subprocess.Popen(
                invocation.argv, stdin=subprocess.DEVNULL,
                stdout=invocation.stdout, stderr=invocation.stderr,
                cwd="/", env={"LANG": "C.UTF-8"}, pass_fds=invocation.pass_fds,
                start_new_session=True,
            )
            confirmed = True
        finally:
            owner.allocation_finished(confirmed=confirmed)
        end = monotonic() + 1
        while not owner.receive():
            assert monotonic() < end, "original native waiter not acknowledged"
            sleep(0.005)
        owner.authorize()
        return owner.incarnation

    def observe(self, role):
        value = self.owners[role].observe()
        # Exit success requires EOF and group retirement, rather than a race
        # between waitid and the final pipe drain. Failure is never hidden.
        running = value.waiter.running or (value.waiter.exit_code == 0 and not value.completed)
        return Observation(value.incarnation, running,
                           None if running else value.waiter.exit_code,
                           value.output.stdout, value.output.stderr)

    def stop(self, role):
        owner = self.owners[role]
        clean = owner.stop()
        if owner.collected_status is not None:
            # Original product pidfd already reaped this waiter. Prevent fixture
            # Popen from issuing another wait by PID during destruction.
            self.processes[role].returncode = owner.collected_status.exit_code
        return clean

    def close(self):
        with ExitStack() as cleanup:
            for role in self.started:
                cleanup.callback(self._close_role, role)

    def _close_role(self, role):
        owner = self.owners[role]
        try:
            assert self.stop(role) and self.quiescent(role)
        finally:
            try:
                # Independent fixture teardown only, after asserting product
                # cleanup. Never a fallback accepted as successful cleanup.
                if owner._group._created:
                    emergency_cleanup(Path("/sys/fs/cgroup/system.slice") / owner._group.name,
                                      self.processes.get(role))
            finally:
                owner.close()
