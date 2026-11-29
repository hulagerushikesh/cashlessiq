"""Disposable Linux CI: actual atomic allocation, fixed exec and permanent IDs."""

import os
import shutil
import signal
import socket
import ssl
import struct
import subprocess
import sys
from pathlib import Path
from time import monotonic, sleep

from scripts import package_agent_native as native
from scripts.test_agent_single_call_cgroup import emergency_cleanup, guard, prepare_controllers

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path("/opt/cashlessiq-agent")
SOURCE = ROOT / "deploy/agent-controller/native/single-call-launch.c"
PRIVATE = (Path("/run/ciq-agent-single-call"), Path("/run/ciq-agent-provider"),
           Path("/var/lib/cashlessiq-agent"))
WRITABLE = ((PRIVATE[0] / "ipc", 53003, 0o755),
            (PRIVATE[1] / "ipc", 53004, 0o755),
            (PRIVATE[2] / "single-call/retained", 53003, 0o700))
ENV = {"LANG": "C.UTF-8"}
ERROR = b"single_call_launch_unavailable\n"


def run(*args):
    return subprocess.run(args, check=True, capture_output=True, timeout=20)


def build(destination, extra=(), *, source=SOURCE):
    run("cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion",
        "-fstack-protector-strong", "-D_FORTIFY_SOURCE=2", "-fPIE", "-pie",
        "-Wl,-z,relro,-z,now", str(source), *extra, "-o", str(destination))


def reviewed_binary():
    """CI only: the upstream successful build supplies identity outside its artifact."""
    files = native.verified_files(
        ROOT / "output/agent-native", os.environ.get("CIQ_AGENT_NATIVE_REVISION"),
        os.environ.get("CIQ_AGENT_NATIVE_MANIFEST_SHA256"),
    )
    # Failure-injection helper binaries below compile the same selected source.
    # Never accept a different working-tree source for those comparisons.
    if SOURCE.read_bytes() != files[native.SOURCE_FILE]:
        raise ValueError("Native acceptance source differs from reviewed build")
    return files[native.BINARY]


def spawn(binary, group, role, *, environment=None, fd=None, arguments=None,
          writers=None, gate_action="start", provider_address="1.1.1.1"):
    selected = group._group if fd is None else fd
    host, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    host.settimeout(3)
    process = None
    try:
        process = subprocess.Popen(
            (str(binary), *(arguments if arguments is not None else
                            (role, str(selected), str(child.fileno())))),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE if writers is None else writers[0],
            stderr=subprocess.PIPE if writers is None else writers[1],
            cwd="/", env=ENV if environment is None else environment,
            pass_fds=(selected, child.fileno()), start_new_session=True,
        )
        child.close()
        process._launch_gate = host
        process._waiter_fd = None
        raw, ancillary, flags, _ = host.recvmsg(128, socket.CMSG_SPACE(4),
                                               socket.MSG_CMSG_CLOEXEC)
        if raw:  # Earlier argument/policy refusals exit without a handoff.
            assert raw == b"single_call_waiter_ready\n" and not flags & ~socket.MSG_CMSG_CLOEXEC
            assert (len(ancillary) == 1
                    and ancillary[0][:2] == (socket.SOL_SOCKET, socket.SCM_RIGHTS))
            assert len(ancillary[0][2]) == 4
            process._waiter_fd = struct.unpack("i", ancillary[0][2])[0]
            assert os.waitid(os.P_PIDFD, process._waiter_fd,
                             os.WEXITED | os.WNOHANG | os.WNOWAIT) is None
            if gate_action == "start":
                packet = b"single_call_start\n"
                if role == "provider":
                    packet += socket.inet_pton(socket.AF_INET, provider_address)
                assert host.send(packet) == len(packet)
            elif gate_action == "bad":
                host.send(b"unreviewed_start\n")
            elif gate_action == "disconnect":
                host.close()
            elif gate_action in ("missing-address", "extra-address", "short-address"):
                packet = b"single_call_start\n"
                if gate_action != "missing-address":
                    packet += b"\x01\x01\x01" if gate_action == "short-address" else b"\x01" * 4
                host.send(packet)
            else:
                assert gate_action == "hold"
        return process
    except BaseException:
        host.close()
        if process is not None:
            process.wait(timeout=4)
        raise
    finally:
        child.close()



def prepare_runtime():
    # Exact fixed path, no test selector/backdoor in production C. Only public
    # identity source and dummy runners are copied; no plans, network or secrets.
    run("/usr/bin/python3", "-m", "venv", "--without-pip", str(RUNTIME / "venv"))
    library = next((RUNTIME / "venv/lib").glob("python*/site-packages"))
    package = library / "ciq_api"
    package.mkdir(mode=0o755)
    (package / "__init__.py").touch(mode=0o644)
    shutil.copyfile(ROOT / "apps/api/src/ciq_api/agent_single_call_identity.py",
                    package / "agent_single_call_identity.py")
    for module in ("agent_https_transport", "agent_https_process", "agent_https_worker"):
        shutil.copyfile(ROOT / "apps/api/src/ciq_api" / (module + ".py"),
                        package / (module + ".py"))
    worker = package / "agent_https_worker.py"
    worker.write_text('''
# CI-only trust root and DNS tripwire. The actual worker follows unchanged.
import socket, ssl
from pathlib import Path
from ciq_api import agent_https_transport as transport
def no_dns(*args, **kwargs):
    raise AssertionError("dummy TLS must not resolve")
socket.getaddrinfo = no_dns
def context():
    value = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    mode = Path("/opt/cashlessiq-agent/expected").read_text().splitlines()[1]
    if mode != "tls-untrusted":
        value.load_verify_locations(cafile="/opt/cashlessiq-agent/tls-ca.pem")
    return value
transport._tls_context = context
''' + worker.read_text())
    # Verify membership during interpreter initialization, before role entry.
    # The real identity launcher then permanently drops UID/GID and fixed-execs
    # each dummy role. Any failed assertion is fatal, including sitecustomize.
    (library / "sitecustomize.py").write_text('''
import os
try:
    from pathlib import Path
    expected = Path("/opt/cashlessiq-agent/expected").read_text().splitlines()[0]
    assert Path("/proc/self/cgroup").read_text() == "0::/system.slice/" + expected + "\\n"
    assert os.geteuid() in (0, 53002, 53003, 53004)
    host_network = Path("/opt/cashlessiq-agent/host-network").read_text()
    assert (os.readlink("/proc/self/ns/net") != host_network) == expected.endswith("-receipt")
    assert all(os.statvfs(path).f_flag & os.ST_RDONLY for path in
               ("/", "/tmp", "/opt/cashlessiq-agent", "/sys/fs/cgroup"))
    assert all(int(fd) < 3 or not Path("/proc/self/fd/" + fd).exists()
               for fd in os.listdir("/proc/self/fd"))
except BaseException:
    os._exit(118)
''')
    for uid, module in (
        (53002, "agent_single_call_runner"),
        (53003, "agent_single_call_receipt_runner"),
        (53004, "agent_single_call_provider_runner"),
    ):
        from ciq_api.agent_single_call_supervisor import READY
        role = {53002: "custody", 53003: "receipt", 53004: "provider"}[uid]
        (package / (module + ".py")).write_text(f'''
import errno, os, resource, signal, time
from pathlib import Path
assert os.getresuid() == ({uid},)*3 and os.getresgid() == ({uid},)*3
assert os.getgroups() == []
assert os.sched_getscheduler(0) == os.SCHED_OTHER
assert resource.getrlimit(resource.RLIMIT_RTPRIO) == (0, 0)
assert resource.getrlimit(resource.RLIMIT_MEMLOCK) == (0, 0)
assert not set(os.environ) - {{"LANG", "LC_CTYPE"}}
assert Path("/proc/self/status").read_text().split("NoNewPrivs:")[1].splitlines()[0].strip()=="1"
mode = Path("/opt/cashlessiq-agent/expected").read_text().splitlines()[1]
marker = {READY[role]!r}
if mode.startswith("tls-"):
    assert {uid} == 53004
    import hashlib
    from ciq_api.agent_https_process import BoundedHTTPSProcess, ERROR
    body = b'{{"synthetic":"native TLS probe"}}'
    attempt = BoundedHTTPSProcess(python="/opt/cashlessiq-agent/venv/bin/python",
        hostname="reviewed-account.snowflakecomputing.com", token="DUMMY-native-TLS",
        request_sha256=hashlib.sha256(body).hexdigest(), body=body,
        address_ipv4="1.1.1.2" if mode == "tls-policy-mismatch" else "1.1.1.1")
    try:
        assert attempt.exchange(timeout=2) == b'{{"synthetic":"native TLS reply"}}'
        assert mode == "tls-valid"
    except ValueError as error:
        assert str(error) == ERROR and mode != "tls-valid"
    else:
        try:
            attempt.exchange(timeout=2)
        except ValueError as error:
            assert str(error) == ERROR
        else:
            os._exit(119)
    os.write(1, marker)
    os._exit(0)
if mode == "network-waiter-loss":
    import socket
    assert {uid} in (53002, 53004)
    os.write(1, b"POLICY_READY\\n")
    deadline = time.monotonic() + 3
    while not Path("/opt/cashlessiq-agent/continue").exists():
        assert time.monotonic() < deadline
        time.sleep(0.005)
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        client.connect(("127.0.0.1", 5433))
    except OSError as error:
        assert error.errno == errno.EPERM
    else:
        os._exit(119)
    client.close()
    os.write(1, b"POLICY_RETAINED\\n")
    time.sleep(12)
    os._exit(0)
if mode in ("network", "provider-network"):
    import socket
    provider = mode == "provider-network"
    assert {uid} == (53004 if provider else 53002)
    for family, kind in ((socket.AF_INET, socket.SOCK_DGRAM),
                         (socket.AF_INET6, socket.SOCK_STREAM)):
        try:
            wrong = socket.socket(family, kind)
        except OSError as error:
            assert error.errno == errno.EPERM
        else:
            wrong.close()
            os._exit(119)
    for destination in (("127.0.0.1", 5433), ("127.0.0.2", 443), ("192.0.2.1", 443)):
        wrong = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        wrong.settimeout(0.2)
        try:
            wrong.connect(destination)
        except OSError as error:
            assert error.errno == errno.EPERM
        else:
            os._exit(119)
        finally:
            wrong.close()
    operations = [("bind", (("127.0.0.1", 0),))]
    if not provider:
        operations += [("listen", (1,)), ("accept", ())]
    for method, args in operations:
        wrong = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            getattr(wrong, method)(*args)
        except OSError as error:
            assert error.errno == errno.EPERM
        else:
            os._exit(119)
        finally:
            wrong.close()
    client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    client.settimeout(0.5)
    client.connect(("127.0.0.1", 443 if provider else 5432))
    client.sendall(b"PUBLIC SQL probe")
    assert client.recv(32) == b"PUBLIC SQL ack"
    client.close()
    if provider:
        # IPv4 bind denial must not break the required pathname Unix server.
        endpoint = "/run/ciq-agent-provider/ipc/policy.sock"
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(endpoint)
        listener.listen(1)
        listener.close()
        os.unlink(endpoint)
    os.write(1, marker)
    os._exit(0)
if mode == "mounts":
    import socket, sqlite3
    writable = {uid} == 53003
    probe = Path("/opt/cashlessiq-agent/probe-{uid}")
    try:
        (probe / "denied").write_bytes(b"must not persist")
    except OSError as error:
        assert error.errno == errno.EROFS
    else:
        os._exit(119)
    allowed = {{53002: (), 53003: ("/run/ciq-agent-single-call/ipc",
               "/var/lib/cashlessiq-agent/single-call/retained"),
               53004: ("/run/ciq-agent-provider/ipc",)}}[{uid}]
    for path in allowed:
        assert not os.statvfs(path).f_flag & os.ST_RDONLY
        target = Path(path) / "dummy.sock"
        listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        listener.bind(str(target))
        listener.close()
        target.unlink()
    if writable:
        assert socket.if_nameindex() == [(1, "lo")]
        for family, destination in ((socket.AF_INET, ("127.0.0.1", 5432)),
                                    (socket.AF_INET, ("192.0.2.1", 443)),
                                    (socket.AF_INET6, ("::1", 5432))):
            client = socket.socket(family, socket.SOCK_STREAM)
            client.settimeout(0.2)
            try:
                client.connect(destination)
            except OSError:
                pass
            else:
                os._exit(119)
            finally:
                client.close()
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.settimeout(0.5)
        client.connect("/run/ciq-agent-single-call/ipc/host.sock")
        client.sendall(b"PUBLIC namespace probe")
        assert client.recv(32) == b"PUBLIC namespace ack"
        client.close()
        target = Path(allowed[1]) / "dummy.sqlite3"
        database = sqlite3.connect(target)
        database.execute("PRAGMA journal_mode=DELETE")
        database.execute("CREATE TABLE probe (value INTEGER)")
        database.execute("INSERT INTO probe VALUES (1)")
        database.commit()
        assert database.execute("SELECT value FROM probe").fetchall() == [(1,)]
        database.close()
        target.unlink()
    os.write(1, marker)
    os._exit(0)
if mode == "memory":
    retained = []
    for _ in range(96):  # At most 384 MiB even if the reviewed cap is broken.
        block = bytearray(4 * 1024 * 1024)
        for offset in range(0, len(block), 4096):
            block[offset] = 1  # Actually fault writable pages, not lazy mappings.
        retained.append(block)
    os._exit(119)  # A missing OOM limit must fail, never become a passing control.
if mode == "tasks":
    for _ in range(40):  # Bounded even if pids.max enforcement is broken.
        try:
            pid = os.fork()
        except OSError as error:
            assert error.errno == errno.EAGAIN
            os.write(1, b"TASK_LIMIT\\n")
            time.sleep(12)
            os._exit(0)
        if pid == 0:
            os.setsid()
            time.sleep(12)
            os._exit(0)
    os._exit(119)
if mode == "cpu":
    end = time.monotonic() + 2
    while time.monotonic() < end:
        pass
    os.write(1, b"CPU_LIMIT\\n")
    os._exit(0)
if mode == "marker":
    for byte in marker:
        os.write(1, bytes([byte]))
        time.sleep(0.002)
    os._exit(0)
if mode == "flood":
    os.write(1, b"X" * 1048576)
    os._exit(0)
if mode == "diagnostic":
    os.write(1, marker)
    os.write(2, b"PRIVATE dummy diagnostic")
    os._exit(0)
if mode == "inherited":
    if os.fork() == 0:
        os.setsid()
        time.sleep(12)
        os._exit(0)
    os.write(1, marker)
    os._exit(0)
if mode == "exit":
    os._exit(0)
if mode == "signal":
    os.kill(os.getpid(), signal.SIGTERM)
pid = os.fork()
if pid == 0:
    os.setsid()
    os.write(1, b"CHILD\\n")
else:
    os.write(1, b"MAIN\\n")
time.sleep(12)
os._exit(0)
''')
    # Root-owned, public and immutable to the fixed dummy identities.
    for path in RUNTIME.rglob("*"):
        if not path.is_symlink():
            path.chmod(0o755 if path.is_dir() or path.name == "python" else 0o644)


def prepare_layout():
    (RUNTIME / "host-network").write_text(os.readlink("/proc/self/ns/net"))
    for base in PRIVATE:
        base.mkdir(mode=0o755)
    (PRIVATE[2] / "single-call").mkdir(mode=0o755)
    for path, owner, mode in WRITABLE:
        path.mkdir(mode=mode)
        os.chown(path, owner, owner)
        path.chmod(mode)
    for uid in (53002, 53003, 53004):
        probe = RUNTIME / ("probe-" + str(uid))
        probe.mkdir(mode=0o700)
        os.chown(probe, uid, uid)


def prepare_network():
    # The job must enter a NEW namespace before this module. Refuse the original
    # host view or any inherited interface/route rather than modifying it.
    assert os.readlink("/proc/self/ns/net") != os.readlink("/proc/1/ns/net")
    assert socket.if_nameindex() == [(1, "lo")]
    assert not run("ip", "-4", "route", "show").stdout.strip()
    assert not run("ip", "-6", "route", "show").stdout.strip()
    run("ip", "link", "set", "lo", "up")
    run("ip", "address", "add", "1.1.1.1/32", "dev", "lo")


def tls_scenario(module, binary, mode):
    from ciq_api.agent_single_call_supervisor import READY
    group = module.OwnedSingleCallCgroup("provider")
    path = Path(module.PARENT) / group.name
    process = None
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    cert, key = RUNTIME / "tls-cert.pem", RUNTIME / "tls-key.pem"
    ca, ca_key = RUNTIME / "tls-ca.pem", RUNTIME / "tls-ca-key.pem"
    csr, extensions = RUNTIME / "tls.csr", RUNTIME / "tls.ext"
    hostname = ("wrong.example" if mode == "tls-hostname"
                else "reviewed-account.snowflakecomputing.com")
    try:
        run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-nodes", "-keyout", str(ca_key), "-out", str(ca), "-days", "1",
            "-subj", "/CN=Synthetic native TLS CA", "-addext", "basicConstraints=critical,CA:TRUE",
            "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        run("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256",
            "-nodes", "-keyout", str(key), "-out", str(csr),
            "-subj", "/CN=Synthetic native TLS server")
        extensions.write_text("basicConstraints=critical,CA:FALSE\n"
                              "keyUsage=critical,digitalSignature\n"
                              "extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\n"
                              "authorityKeyIdentifier=keyid,issuer\nsubjectAltName=DNS:" + hostname)
        run("openssl", "x509", "-req", "-in", str(csr), "-CA", str(ca), "-CAkey", str(ca_key),
            "-set_serial", "1", "-days", "1", "-extfile", str(extensions), "-out", str(cert))
        ca_key.chmod(0o600)
        ca.chmod(0o644)
        key.chmod(0o600)
        cert.chmod(0o644)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        sni = []
        context.set_servername_callback(lambda _socket, name, _context: sni.append(name))
        listener.settimeout(0.5 if mode == "tls-policy-mismatch" else 3)
        # Several sequential certificate controls share the one fixed HTTPS
        # destination inside this invocation-owned namespace. Permit TIME_WAIT
        # reuse, never SO_REUSEPORT or adoption of an existing listener.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        # This public-looking IP exists ONLY on loopback in a fresh, unrouted
        # namespace. No TCP redirection/mock: actual pinned connect/TLS runs.
        listener.bind(("1.1.1.1", 443))
        listener.listen(1)
        group.prepare()
        (RUNTIME / "expected").write_text(group.name + "\n" + mode + "\n")
        process = spawn(binary, group, "provider")
        request = b""
        if mode == "tls-policy-mismatch":
            try:
                peer, _ = listener.accept()
            except TimeoutError:
                pass
            else:
                peer.close()
                raise AssertionError("kernel mismatch reached dummy server")
        else:
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(2)
                try:
                    with context.wrap_socket(peer, server_side=True) as secured:
                        while b"\r\n\r\n" not in request:
                            chunk = secured.recv(4096)
                            assert chunk and len(request) + len(chunk) <= 8192
                            request += chunk
                        headers, body = request.split(b"\r\n\r\n", 1)
                        expected = b'{"synthetic":"native TLS probe"}'
                        while len(body) < len(expected):
                            chunk = secured.recv(4096)
                            assert chunk and len(body) + len(chunk) <= 8192
                            body += chunk
                        assert mode == "tls-valid" and body == expected
                        assert headers.startswith(b"POST /api/v2/cortex/agent:run HTTP/1.1\r\n")
                        assert b"\r\nHost: reviewed-account.snowflakecomputing.com\r\n" in headers
                        assert b"\r\nAuthorization: Bearer DUMMY-native-TLS\r\n" in headers
                        reply = b'{"synthetic":"native TLS reply"}'
                        secured.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                                        + b"Content-Length: " + str(len(reply)).encode()
                                        + b"\r\nConnection: close\r\n\r\n" + reply)
                except ssl.SSLError:
                    assert mode in ("tls-hostname", "tls-untrusted") and not request
            assert sni == ["reviewed-account.snowflakecomputing.com"]
        output, errors = process.communicate(timeout=3)
        assert process.returncode == 0 and output == READY["provider"] and not errors
        assert group.quiescent() and group.resource_limited()
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            listener.close()
            group.close()
            for item in (key, cert, ca, ca_key, csr, extensions):
                item.unlink(missing_ok=True)


def network_lifetime_scenario(module, binary, installer, mode, role="custody"):
    import selectors
    group = module.OwnedSingleCallCgroup(role)
    path = Path(module.PARENT) / group.name
    process = None
    release = RUNTIME / "continue"
    def line():
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            assert selector.select(3)
            return os.read(process.stdout.fileno(), 64)
    try:
        group.prepare()
        (RUNTIME / "expected").write_text(group.name + "\n" + (
            "network-waiter-loss" if mode == "waiter-death" else "marker") + "\n")
        if mode == "existing-policy":
            result = subprocess.run((str(installer), str(group._group), role), cwd="/", env=ENV,
                                    stdin=subprocess.DEVNULL, capture_output=True,
                                    pass_fds=(group._group,), timeout=3)
            assert result.returncode == 0 and result.stdout == result.stderr == b""
        process = spawn(binary, group, role)
        if mode == "existing-policy":
            raw, errors = process.communicate(timeout=3)
            assert process.returncode == 125 and not raw and errors == ERROR
        else:
            assert line() == b"POLICY_READY\n"
            # Fault injection only: simulate unexpected root waiter SIGKILL while
            # the role is still alive. Runtime terminate() requires group stop first.
            signal.pidfd_send_signal(process._waiter_fd, signal.SIGKILL)
            assert process.wait(timeout=3) == -signal.SIGKILL
            assert not group.quiescent()
            release.write_text("public fixture release")
            assert line() == b"POLICY_RETAINED\n"
            assert not group.quiescent() and group.stop()
        assert group.quiescent()
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            group.close()
            if release.exists():
                release.unlink()


def network_scenario(module, binary, role="custody"):
    from ciq_api.agent_single_call_supervisor import READY
    group = module.OwnedSingleCallCgroup(role)
    path = Path(module.PARENT) / group.name
    process = None
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    peer = None
    try:
        listener.settimeout(3)
        # Disposable guarded runner only. Refuse an occupied port; no existing
        # PostgreSQL process is stopped, queried or adopted for this fixture.
        listener.bind(("127.0.0.1", 443 if role == "provider" else 5432))
        listener.listen(1)
        group.prepare()
        (RUNTIME / "expected").write_text(group.name + "\n" + (
            "provider-network" if role == "provider" else "network") + "\n")
        # Test-only raw root gate pins a local dummy peer. The production Python
        # gate rejects loopback and never discovers/resolves a destination.
        process = spawn(binary, group, role, provider_address="127.0.0.1")
        peer, _ = listener.accept()
        peer.settimeout(1)
        assert peer.recv(32) == b"PUBLIC SQL probe"
        peer.sendall(b"PUBLIC SQL ack")
        output, errors = process.communicate(timeout=3)
        assert process.returncode == 0 and output == READY[role] and not errors
        assert group.quiescent() and group.resource_limited()
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            if peer is not None:
                peer.close()
            listener.close()
            group.close()


def mount_scenario(module, binary, role, invalid=None):
    from ciq_api.agent_single_call_supervisor import READY
    group = module.OwnedSingleCallCgroup(role)
    path = Path(module.PARENT) / group.name
    process = None
    target = WRITABLE[1][0]
    saved = target.with_name("ipc-original")
    listener = None
    peer = None
    try:
        group.prepare()
        (RUNTIME / "expected").write_text(group.name + "\nmounts\n")
        if invalid in ("missing", "symlink"):
            target.rename(saved)
            if invalid == "symlink":
                target.symlink_to(saved, target_is_directory=True)
        elif invalid == "owner":
            os.chown(target, 0, 0)
        elif invalid == "writable":
            target.chmod(0o775)
        elif invalid == "mode":
            target.chmod(0o700)
        if role == "receipt" and not invalid:
            listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            listener.settimeout(3)
            endpoint = WRITABLE[0][0] / "host.sock"
            listener.bind(str(endpoint))
            endpoint.chmod(0o666)
            listener.listen(1)
        process = spawn(binary, group, role)
        if listener is not None:
            peer, _ = listener.accept()
            peer.settimeout(1)
            assert peer.recv(32) == b"PUBLIC namespace probe"
            peer.sendall(b"PUBLIC namespace ack")
        output, errors = process.communicate(timeout=3)
        if invalid:
            assert process.returncode == 125 and output == b"" and errors == ERROR
        else:
            assert process.returncode == 0 and output == READY[role] and errors == b""
        assert group.quiescent() and group.resource_limited()
        # Child mount namespace must never make the controller/host read-only.
        assert not os.statvfs(RUNTIME).f_flag & os.ST_RDONLY
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            group.close()
            if peer is not None:
                peer.close()
            if listener is not None:
                listener.close()
                endpoint.unlink()
            if invalid in ("missing", "symlink"):
                if target.is_symlink():
                    target.unlink()
                saved.rename(target)
            elif invalid:
                os.chown(target, 53004, 53004)
                target.chmod(0o755)


def ready(process):
    import selectors
    raw = b""
    with selectors.DefaultSelector() as selector:
        selector.register(process.stdout, selectors.EVENT_READ)
        deadline = monotonic() + 3
        while raw.count(b"\n") < 2:
            left = deadline - monotonic()
            if left <= 0 or not selector.select(left):
                raise RuntimeError("Atomic launch dummy readiness unconfirmed")
            data = os.read(process.stdout.fileno(), 64)
            if not data:
                raise RuntimeError("Atomic launch dummy exited before readiness")
            raw += data
    assert sorted(raw.splitlines()) == [b"CHILD", b"MAIN"]


def scenario(module, binary, role, mode):
    group = module.OwnedSingleCallCgroup(role)
    path = Path(module.PARENT) / group.name
    process = None
    try:
        group.prepare()
        (RUNTIME / "expected").write_text(group.name + "\n" + mode + "\n")
        process = spawn(binary, group, role)
        if mode == "tree":
            ready(process)
            assert not group.quiescent() and group.stop()
            assert process.wait(timeout=3) == 128 + signal.SIGKILL
            assert not process.stderr.read()
        else:
            output, errors = process.communicate(timeout=3)
            assert process.returncode == (0 if mode == "exit" else 128 + signal.SIGTERM)
            assert output == errors == b"" and group.quiescent() and group.stop()
        assert group.quiescent() and path.exists()
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            group.close()


def denied(module, binary, *, arguments=None, environment=None, ordinary=False, removed=False,
           clone_failure=False, changed_limit=None):
    group = module.OwnedSingleCallCgroup("custody")
    path = Path(module.PARENT) / group.name
    process = None
    fd = None
    try:
        group.prepare()
        if changed_limit is not None:
            name, raw = changed_limit
            (path / name).write_bytes(raw)
            assert not group.resource_limited()
        if removed:
            path.rmdir()
        if ordinary:
            fd = os.open(RUNTIME, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
        process = spawn(binary, group, "custody", arguments=arguments,
                        environment=environment, fd=fd)
        output, errors = process.communicate(timeout=3)
        assert process.returncode == 125 and errors == ERROR
        assert output == (b"ONE_CLONE\n" if clone_failure else b"")
        if not removed:
            assert group.quiescent()
    finally:
        if fd is not None:
            os.close(fd)
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            group.close()


def capture_scenario(module, binary, role, mode):
    from ciq_api.agent_single_call_output import ERROR, OwnedSingleCallOutput
    from ciq_api.agent_single_call_supervisor import READY
    group = module.OwnedSingleCallCgroup(role)
    output = OwnedSingleCallOutput(role)
    path = Path(module.PARENT) / group.name
    process = None
    try:
        group.prepare()
        output.prepare()
        (RUNTIME / "expected").write_text(group.name + "\n" + mode + "\n")
        writers = output.take_writers()
        try:
            # Fixture only. Popen is not proof of production ownership before a
            # lost start ACK; this scenario verifies the actual output boundary.
            process = spawn(binary, group, role, writers=writers)
        finally:
            output.release_writers()
        deadline = monotonic() + 3
        while True:
            assert monotonic() < deadline
            try:
                snapshot = output.observe()
            except ValueError as error:
                assert mode in ("flood", "diagnostic") and str(error) == ERROR
                assert group.stop()
                process.wait(timeout=3)
                try:
                    output.observe()
                except ValueError as repeated:
                    assert str(repeated) == ERROR
                    break
                raise AssertionError("Failed capture was reusable") from None
            assert snapshot.stdout in (b"", READY[role]) and snapshot.stderr == b""
            if mode == "inherited" and (snapshot.drained or process.poll() is not None):
                assert process.wait(timeout=3) == 0 and group.quiescent()
                mode = "retired"  # Native waiter kills descendants before reporting exit.
            if snapshot.drained:
                assert mode in ("marker", "retired") and snapshot.stdout == READY[role]
                assert process.wait(timeout=3) == 0 and group.quiescent() and group.stop()
                break
            sleep(0.005)
        assert group.quiescent()
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            output.close()
            group.close()


def resource_scenario(module, binary, role, mode):
    group = module.OwnedSingleCallCgroup(role)
    path = Path(module.PARENT) / group.name
    process = None
    def counters(name):
        return {key: int(value) for key, value in
                (line.split() for line in (path / name).read_text().splitlines())}
    try:
        group.prepare()
        assert group.resource_limited()
        (RUNTIME / "expected").write_text(group.name + "\n" + mode + "\n")
        before = counters("cpu.stat" if mode == "cpu" else "memory.events")
        process = spawn(binary, group, role)
        if mode == "tasks":
            import selectors
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                assert selector.select(3)
                assert os.read(process.stdout.fileno(), 64) == b"TASK_LIMIT\n"
            assert int((path / "pids.current").read_text()) == 32
            assert counters("pids.events")["max"] >= 1
            assert group.stop() and process.wait(timeout=3) == 128 + signal.SIGKILL
            assert not process.stderr.read()
        else:
            output, errors = process.communicate(timeout=6)
            assert not errors
            if mode == "memory":
                assert process.returncode == 128 + signal.SIGKILL and output == b""
                assert counters("memory.events")["oom_kill"] > before["oom_kill"]
            else:
                assert process.returncode == 0 and output == b"CPU_LIMIT\n"
                assert counters("cpu.stat")["nr_throttled"] > before["nr_throttled"]
            assert group.quiescent() and group.stop()
        assert group.resource_limited() and group.quiescent()
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            group.close()


def owned_launch_scenario(module, binary, mode):
    from ciq_api.agent_single_call_launch import OwnedSingleCallLaunch, WaiterStatus
    from ciq_api.agent_single_call_output import OwnedSingleCallOutput
    from ciq_api.agent_single_call_supervisor import READY
    # All original owners exist before creation can become uncertain.
    group = module.OwnedSingleCallCgroup("custody")
    output = OwnedSingleCallOutput("custody")
    launch = OwnedSingleCallLaunch()
    path = Path(module.PARENT) / group.name
    fixture_process = None
    try:
        group.prepare()
        output.prepare()
        launch.prepare()
        fd = launch.take_descriptor()
        writers = output.take_writers()
        (RUNTIME / "expected").write_text(group.name + "\n" + (
            "marker" if mode == "complete" else "tree") + "\n")
        try:
            # Popen return is fixture bookkeeping ONLY. The product gate retains
            # its own original pidfd and uses only it for observe/signal/reap.
            fixture_process = subprocess.Popen(
                (str(binary), "custody", str(group._group), str(fd)),
                stdin=subprocess.DEVNULL, stdout=writers[0], stderr=writers[1],
                cwd="/", env=ENV, pass_fds=(group._group, fd), start_new_session=True,
            )
        finally:
            launch.release_descriptor()
            output.release_writers()
        deadline = monotonic() + 3
        while not launch.receive():
            assert monotonic() < deadline
            sleep(0.005)
        if mode == "creation-ack-lost":
            # Ownership recovered with NO START, no process-return evidence.
            launch.disconnect()
        else:
            launch.authorize()
            if mode == "start-ack-lost":
                # Ignore all start-return evidence after the packet was sent.
                # The private pidfd was already retained before authorization.
                sleep(0.05)
                launch.disconnect()
            elif mode == "waiter-killed":
                sleep(0.05)
                # Fixture-only pause ensures the native waiter cannot race to
                # exit normally when independent application cleanup happens.
                signal.pidfd_send_signal(launch._pidfd, signal.SIGSTOP)
                assert group.stop()  # Independently retire roles before waiter kill.
                launch.terminate()
        snapshot = None
        while True:
            assert monotonic() < deadline
            state = launch.observe()
            if mode == "complete":
                snapshot = output.observe()
            if not state.running and (mode != "complete" or snapshot.drained):
                break
            sleep(0.005)
        expected = 0 if mode == "complete" else 137 if mode == "waiter-killed" else 125
        assert state == WaiterStatus(False, expected)
        assert group.quiescent() and group.resource_limited()
        if mode == "complete":
            assert snapshot.stdout == READY["custody"] and snapshot.stderr == b""
        assert launch.reap() == state
        # Prevent Popen's destructor from attempting another wait after product
        # ownership already reaped the ORIGINAL direct child via P_PIDFD.
        fixture_process.returncode = expected
        assert group.stop() and group.quiescent()
    finally:
        try:
            try:
                launch.disconnect()
            finally:
                if group._created:
                    emergency_cleanup(path, fixture_process)
        finally:
            launch.close()
            output.close()
            group.close()



def owned_role_scenario(module, mode):
    from ciq_api.agent_single_call_role import ERROR as ROLE_ERROR
    from ciq_api.agent_single_call_role import OwnedSingleCallRole
    # The actual product composition owns all three original handles before
    # this explicitly disposable fixture performs allocation. No product allocator
    # or host admission is substituted by a successful Popen return.
    owner = OwnedSingleCallRole("custody")
    group = owner._group
    path = Path(module.PARENT) / group.name
    process = None
    try:
        owner.prepare()
        invocation = owner.offer()
        fixture_mode = (mode if mode in ("inherited", "diagnostic", "flood") else
                        "marker" if mode == "complete" else "tree")
        (RUNTIME / "expected").write_text(group.name + "\n" + fixture_mode + "\n")
        confirmed = False
        try:
            process = subprocess.Popen(
                invocation.argv, stdin=subprocess.DEVNULL,
                stdout=invocation.stdout, stderr=invocation.stderr,
                cwd="/", env=ENV, pass_fds=invocation.pass_fds, start_new_session=True,
            )
            confirmed = mode != "creation-ack-lost"
        finally:
            owner.allocation_finished(confirmed=confirmed)
        deadline = monotonic() + 3
        while not owner.receive():
            assert monotonic() < deadline
            sleep(0.005)
        if mode == "creation-ack-lost":
            try:
                owner.authorize()
            except ValueError as error:
                assert str(error) == ROLE_ERROR
            else:
                raise AssertionError("Uncertain allocation authorized START")
        else:
            if mode == "start-ack-lost":
                original = owner._launch.authorize
                def lost(**kwargs):
                    original(**kwargs)
                    raise OSError("DUMMY lost START acknowledgment")
                owner._launch.authorize = lost
                try:
                    owner.authorize()
                except ValueError as error:
                    assert str(error) == ROLE_ERROR
                else:
                    raise AssertionError("Lost START acknowledgment accepted")
            else:
                owner.authorize()
            if mode == "waiter-killed":
                sleep(0.05)
                signal.pidfd_send_signal(owner._launch._pidfd, signal.SIGSTOP)
                assert group.stop()
                owner._launch.terminate()
                while owner._launch.observe().running:
                    assert monotonic() < deadline
                    sleep(0.005)
            elif mode in ("complete", "inherited", "diagnostic", "flood"):
                while True:
                    assert monotonic() < deadline
                    try:
                        observation = owner.observe()
                    except ValueError as error:
                        assert mode in ("diagnostic", "flood") and str(error) == ROLE_ERROR
                        break
                    if observation.completed:
                        assert mode in ("complete", "inherited")
                        break
                    sleep(0.005)
        assert owner.stop() and owner.stop() and group.quiescent()
        assert owner.collected_status is not None
        if mode in ("complete", "inherited"):
            assert owner.collected_status.exit_code == 0
        # Reaping occurred only through the original product pidfd. Prevent the
        # fixture Popen destructor from attempting a second wait by numeric PID.
        process.returncode = owner.collected_status.exit_code
        try:
            owner.authorize()
        except ValueError as error:
            assert str(error) == ROLE_ERROR
        else:
            raise AssertionError("Stopped role authorized another START")
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            owner.close()


def gate_scenario(module, binary, mode, role="custody"):
    group = module.OwnedSingleCallCgroup(role)
    path = Path(module.PARENT) / group.name
    process = None
    try:
        group.prepare()
        (RUNTIME / "expected").write_text(group.name + "\ntree\n")
        invalid = ("bad", "disconnect", "hold", "missing-address", "extra-address", "short-address")
        process = spawn(binary, group, role, gate_action=mode if mode in invalid else "start")
        if mode == "lost-ack":
            ready(process)
            # No start-return acknowledgment is consulted: the original handle
            # and endpoint were retained before START. EOF retires the tree.
            process._launch_gate.close()
        output, errors = process.communicate(timeout=5)
        assert process.returncode == 125 and errors == ERROR
        if mode in invalid:
            assert output == b""  # No role process before exact start authority.
        assert group.quiescent()
    finally:
        try:
            if group._created:
                emergency_cleanup(path, process)
        finally:
            group.close()


def main():
    guard()  # Same explicit disposable-root opt-in; no Mac/local path.
    payload = reviewed_binary()  # Deny missing/mismatched artifact before any host mutation.
    prepare_network()
    prepare_controllers()
    from ciq_api import agent_single_call_cgroup as module
    for uid in (53003, 53004):
        import grp
        import pwd
        for lookup in (pwd.getpwuid, grp.getgrgid):
            try:
                lookup(uid)
            except KeyError:
                continue
            raise RuntimeError("Atomic launch refuses an occupied dummy identity")
    if any(path.exists() or path.is_symlink() for path in (RUNTIME, *PRIVATE)):
        raise RuntimeError("Atomic launch refuses existing runtime/private fixture paths")
    RUNTIME.mkdir(mode=0o755)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("Interrupted atomic launch acceptance"))
    try:
        prepare_runtime()
        prepare_layout()
        binary = RUNTIME / "launch"
        with binary.open("xb") as stream:
            stream.write(payload)
        binary.chmod(0o500)
        # Exact fixed product invocation path, containing the same reviewed ELF.
        native_path = RUNTIME / "native"
        native_path.mkdir(mode=0o700)
        with (native_path / "single-call-launch").open("xb") as stream:
            stream.write(payload)
        (native_path / "single-call-launch").chmod(0o500)
        print("PASS: actual kernel acceptance uses reviewed Debian native ELF SHA-256 "
              + native.release.review.sha256(payload))
        policy_source = RUNTIME / "policy-fixture.c"
        policy_source.write_text("#define main prepared_main\n" + SOURCE.read_text() + '''
#undef main
int main(int argc, char **argv) {
    if (argc != 3) return 119;
    network_policy(descriptor(argv[1]), argv[2], inet_addr("1.1.1.1"));
    return 0;
}
''')
        policy_installer = RUNTIME / "policy-fixture"
        build(policy_installer, source=policy_source)
        for role in ("custody", "provider"):
            for mode in ("existing-policy", "waiter-death"):
                network_lifetime_scenario(module, binary, policy_installer, mode, role)
                print("PASS: original " + role + " kernel policy " + mode + " and cleanup")
            network_scenario(module, binary, role)
        print("PASS: custody kernel policy permits TCP loopback SQL; denies inbound/UDP/IPv6")
        print("PASS: provider kernel policy pins TCP IPv4 port 443; denies other IP/UDP/IPv6/bind")
        for mode in ("tls-valid", "tls-hostname", "tls-untrusted", "tls-policy-mismatch"):
            tls_scenario(module, binary, mode)
            print("PASS: native provider/isolated worker/pinned TLS " + mode + " and cleanup")
        for role in ("receipt", "provider", "custody"):
            mount_scenario(module, binary, role)
            print("PASS: native read-only mount namespace and exact writable leaves for " + role)
        print("PASS: receipt isolated network denies IP and preserves original pathname Unix IPC")
        for invalid in ("missing", "symlink", "owner", "writable", "mode"):
            mount_scenario(module, binary, "provider", invalid)
            print("PASS: native writable leaf " + invalid + " denied without fallback")
        mount_wrapper = RUNTIME / "mount-wrapper.c"
        mount_wrapper.write_text('''
#define _GNU_SOURCE
#include <errno.h>
#include <stdarg.h>
#include <stddef.h>
#include <sys/syscall.h>
#include <unistd.h>
long __real_syscall(long, ...);
long __wrap_syscall(long number, ...) {
    if (number == SYS_mount_setattr) { errno = ENOSYS; return -1; }
    va_list args;
    va_start(args, number);
    if (number == SYS_clone3) {
        void *value = va_arg(args, void *);
        size_t size = va_arg(args, size_t);
        va_end(args);
        return __real_syscall(number, value, size);
    }
    if (number == SYS_pidfd_open) {
        pid_t pid = va_arg(args, pid_t);
        unsigned int options = va_arg(args, unsigned int);
        va_end(args);
        return __real_syscall(number, pid, options);
    }
    if (number != SYS_close_range) _exit(119);
    unsigned int first = va_arg(args, unsigned int);
    unsigned int last = va_arg(args, unsigned int);
    unsigned int flags = va_arg(args, unsigned int);
    va_end(args);
    return __real_syscall(number, first, last, flags);
}
''')
        mount_failure = RUNTIME / "launch-no-mount-setattr"
        build(mount_failure, (str(mount_wrapper), "-Wl,--wrap=syscall"))
        mount_scenario(module, mount_failure, "custody", "syscall")
        print("PASS: unsupported recursive mount policy denies role exec without fallback")
        bpf_wrapper = RUNTIME / "bpf-wrapper.c"
        bpf_source = mount_wrapper.read_text().replace(
            "if (number == SYS_mount_setattr) { errno = ENOSYS; return -1; }",
            "if (number == SYS_bpf) { errno = EPERM; return -1; }",
        ).replace("    if (number != SYS_close_range) _exit(119);", '''
    if (number == SYS_mount_setattr) {
        int fd = va_arg(args, int);
        const char *path = va_arg(args, const char *);
        unsigned int flags = va_arg(args, unsigned int);
        void *value = va_arg(args, void *);
        size_t size = va_arg(args, size_t);
        va_end(args);
        return __real_syscall(number, fd, path, flags, value, size);
    }
    if (number != SYS_close_range) _exit(119);''')
        bpf_wrapper.write_text(bpf_source)
        bpf_failure = RUNTIME / "launch-no-bpf"
        build(bpf_failure, (str(bpf_wrapper), "-Wl,--wrap=syscall"))
        mount_scenario(module, bpf_failure, "custody", "syscall")
        mount_scenario(module, bpf_failure, "provider", "syscall")
        print("PASS: denied custody BPF policy prevents role exec without fallback")
        for mode in ("complete", "creation-ack-lost", "start-ack-lost", "waiter-killed"):
            owned_launch_scenario(module, binary, mode)
            print("PASS: original gate/pidfd/pipe composition " + mode + " and complete cleanup")
        for mode in ("complete", "inherited", "creation-ack-lost", "start-ack-lost",
                     "waiter-killed", "diagnostic", "flood"):
            owned_role_scenario(module, mode)
            print("PASS: composed original role lifecycle " + mode + " and complete cleanup")
        for mode in ("bad", "disconnect", "hold", "lost-ack"):
            gate_scenario(module, binary, mode)
            print("PASS: native pre-allocation gate " + mode + " and original cleanup")
        for role, mode in (("provider", "missing-address"), ("provider", "short-address"),
                           ("custody", "extra-address"), ("receipt", "extra-address")):
            gate_scenario(module, binary, mode, role)
        print("PASS: role-specific provider address gate refuses missing/truncated/foreign pins")
        timer_wrapper = RUNTIME / "timer-wrapper.c"
        timer_wrapper.write_text('''
#define _GNU_SOURCE
#include <sys/timerfd.h>
#include <time.h>
int __real_timerfd_settime(int, int, const struct itimerspec *, struct itimerspec *);
int __wrap_timerfd_settime(int fd, int flags, const struct itimerspec *value,
                          struct itimerspec *old) {
    static int calls = 0;
    struct itimerspec shortened = *value;
    if (++calls == 2) {
        if (clock_gettime(CLOCK_MONOTONIC, &shortened.it_value)) return -1;
        shortened.it_value.tv_nsec += 150000000;
        if (shortened.it_value.tv_nsec >= 1000000000) {
            shortened.it_value.tv_nsec -= 1000000000;
            shortened.it_value.tv_sec++;
        }
    }
    return __real_timerfd_settime(fd, flags, &shortened, old);
}
''')
        timed = RUNTIME / "launch-timed"
        build(timed, (str(timer_wrapper), "-Wl,--wrap=timerfd_settime"))
        gate_scenario(module, timed, "deadline")
        print("PASS: native kernel deadline retires original descendants and root waiter")
        for role in ("receipt", "provider", "custody"):
            scenario(module, binary, role, "tree")
            print("PASS: atomic " + role + " placement, permanent identity and descendant cleanup")
        for mode in ("exit", "signal"):
            scenario(module, binary, "custody", mode)
            print("PASS: original pidfd " + mode + " status and reaping")
        for role in ("receipt", "provider", "custody"):
            capture_scenario(module, binary, role, "marker")
            print("PASS: bounded split-marker capture and EOF for " + role)
        for mode in ("flood", "diagnostic", "inherited"):
            capture_scenario(module, binary, "custody", mode)
            print("PASS: bounded capture " + mode + " control and whole-group retirement")
        for role in ("receipt", "provider", "custody"):
            resource_scenario(module, binary, role, "memory")
            print("PASS: native " + role + " kernel memory OOM boundary and cleanup")
        for mode in ("tasks", "cpu"):
            resource_scenario(module, binary, "custody", mode)
            print("PASS: native kernel " + mode + " enforcement and cleanup")
        for args in ((), ("root", "3"), ("custody", "../3"), ("custody", "2"),
                     ("custody", "99999"), ("custody", "3", "extra")):
            denied(module, binary, arguments=args)
        denied(module, binary, environment={**ENV, "UNREVIEWED": "1"})
        denied(module, binary, ordinary=True)
        denied(module, binary, removed=True)
        print("PASS: invalid selectors, environment, ordinary and removed cgroups denied")
        for changed in (("memory.max", b"max\n"), ("memory.swap.max", b"4096\n"),
                        ("memory.oom.group", b"0\n"), ("pids.max", b"max\n"),
                        ("cpu.max", b"max 100000\n"), ("memory.max", b"134217728\n")):
            denied(module, binary, changed_limit=changed)
            print("PASS: native allocation denied changed " + changed[0])
        # Force each clone3 failure in a separately linked test-only wrapper.
        # Production source has no test switch, alternate launcher or fallback.
        for code in ("ENOSYS", "EPERM", "EINVAL", "EBUSY"):
            wrapper = RUNTIME / "wrapper.c"
            wrapper.write_text('''
#define _GNU_SOURCE
#include <errno.h>
#include <stdarg.h>
#include <sys/syscall.h>
#include <unistd.h>
long __real_syscall(long number, ...);
long __wrap_syscall(long number, ...) {
    if (number == SYS_clone3) {
        if (write(1, "ONE_CLONE\\n", 10) != 10) _exit(119);
        errno = FAILURE;
        return -1;
    }
    va_list args;
    va_start(args, number);
    if (number == SYS_pidfd_open) {
        pid_t pid = va_arg(args, pid_t);
        unsigned int options = va_arg(args, unsigned int);
        va_end(args);
        return __real_syscall(number, pid, options);
    }
    if (number != SYS_close_range) _exit(119);
    unsigned int first = va_arg(args, unsigned int);
    unsigned int last = va_arg(args, unsigned int);
    unsigned int flags = va_arg(args, unsigned int);
    va_end(args);
    return __real_syscall(number, first, last, flags);
}
'''.replace("FAILURE", code))
            failure = RUNTIME / ("launch-" + code)
            build(failure, (str(wrapper), "-Wl,--wrap=syscall"))
            denied(module, failure, clone_failure=True)
            print("PASS: " + code + " clone3 denial without fallback or retry")
        print("PASS: atomic launch fixtures completed; no provider or private inputs")
    finally:
        for path in (*PRIVATE, RUNTIME):
            if path.exists():
                shutil.rmtree(path)
    assert all(not path.exists() for path in (*PRIVATE, RUNTIME))
    print("PASS: all invocation-owned launch processes, cgroups and runtime retired")


if __name__ == "__main__":
    main()
