"""Bounded, opaque TCP relay for the isolated synthetic full-workflow test.

Only the original operator process opens sockets in the outer network namespace.
The child has a loopback-only namespace and receives connected TCP descriptors
over its original private socketpair. It never receives a routable interface,
DNS resolver, proxy credentials, or a destination selector from the application.
TLS, SQL channel binding and HTTP authentication remain end-to-end.
"""

import array
import ipaddress
import json
import os
import select
import signal
import socket
import subprocess
import sys
from contextlib import ExitStack, suppress
from pathlib import Path
from threading import Lock, Thread
from time import monotonic

HISTORY_IP = "10.42.0.3"
EXECUTION_IP = "10.42.0.2"
PROVIDER_IP = "1.1.1.1"
GOOGLE_HOSTS = {b"i": "iamcredentials.googleapis.com", b"g": "storage.googleapis.com"}
LISTENERS = {b"h": (HISTORY_IP, 5432), b"i": ("127.0.0.2", 443), b"g": ("127.0.0.3", 443)}
MAX_CONNECTIONS = 4096
MAX_ACTIVE = 8
TARGET_LIMITS = {b"h": 2048, b"i": 4, b"g": 1000}
ERROR = "isolated test relay unavailable"


def require(value):
    if not value:
        raise RuntimeError(ERROR)


def live_targets():
    """Resolve the two fixed Google names once, outside the isolated namespace."""
    require(sys.platform == "linux" and os.geteuid() == 0)
    addresses = json.loads(subprocess.check_output(("ip", "-j", "-4", "addr", "show"), timeout=4))
    require(
        sum(
            row.get("local") == EXECUTION_IP
            for interface in addresses
            for row in interface.get("addr_info", [])
        )
        == 1
    )
    result = {b"h": (HISTORY_IP, 5432)}
    for tag, name in GOOGLE_HOSTS.items():
        candidates = sorted(
            {
                row[4][0]
                for row in socket.getaddrinfo(
                    name, 443, socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP
                )
            }
        )
        require(
            candidates
            and len(candidates) <= 32
            and all(ipaddress.IPv4Address(address).is_global for address in candidates)
        )
        result[tag] = (candidates[0], 443)
    return result


def isolated(namespace):
    require(os.readlink("/proc/self/ns/net") == os.readlink(namespace))
    require(set(name for _, name in socket.if_nameindex()) == {"lo"})
    require(not Path("/proc/net/route").read_text().splitlines()[1:])
    addresses = json.loads(
        subprocess.check_output(("ip", "-j", "-4", "addr", "show", "dev", "lo"), timeout=4)
    )
    expected = {"127.0.0.1", HISTORY_IP, PROVIDER_IP}
    require(len(addresses) == 1 and expected <= {row["local"] for row in addresses[0]["addr_info"]})
    for address in (HISTORY_IP, PROVIDER_IP):
        route = json.loads(
            subprocess.check_output(("ip", "-j", "route", "get", address), timeout=4)
        )
        require(len(route) == 1 and route[0].get("type") == "local" and route[0]["dev"] == "lo")
    require(
        not any(
            line.split()[0] == "0" * 32 and line.split()[1] == "00" and line.split()[-1] != "lo"
            for line in Path("/proc/net/ipv6_route").read_text().splitlines()
        )
    )


def hosts_bytes():
    return (
        b"127.0.0.1 localhost\n127.0.0.2 iamcredentials.googleapis.com\n"
        b"127.0.0.3 storage.googleapis.com\n"
    )


def copy_stream(left, right):
    """No TLS termination, application message parsing, or payload recording."""
    ends = {left: right, right: left}
    deadline = monotonic() + 120
    for endpoint in ends:
        # TLS handshake and HTTP records can arrive in separate small writes.
        # Avoid adding a Nagle/delayed-ACK wait at each hop of the opaque relay.
        endpoint.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        endpoint.settimeout(4)
    while ends and monotonic() < deadline:
        ready, _, _ = select.select(list(ends), [], [], max(0, min(8, deadline - monotonic())))
        if not ready:
            return
        for source in ready:
            target = ends[source]
            chunk = source.recv(65536)
            if chunk:
                target.sendall(chunk)
            else:
                del ends[source]
                with suppress(OSError):
                    target.shutdown(socket.SHUT_WR)


def request_socket(control, tag, lock):
    with lock:
        control.sendall(tag)
        data, ancillary, flags, _ = control.recvmsg(
            2, socket.CMSG_SPACE(array.array("i").itemsize), socket.MSG_CMSG_CLOEXEC
        )
    descriptors = []
    for level, kind, raw in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            values = array.array("i")
            values.frombytes(raw[: len(raw) - len(raw) % values.itemsize])
            descriptors.extend(values)
    try:
        require(
            data == b"+"
            and not flags & ~(socket.MSG_CMSG_CLOEXEC | socket.MSG_EOR)
            and len(descriptors) == 1
            and len(ancillary) == 1
        )
        descriptor = descriptors.pop()
        return socket.socket(fileno=descriptor)
    finally:
        for descriptor in descriptors:
            os.close(descriptor)


def namespace_child(namespace, descriptor):
    isolated(namespace)
    control = socket.socket(fileno=descriptor)
    require(control.family == socket.AF_UNIX and control.type == socket.SOCK_SEQPACKET)
    control.settimeout(4)
    stopped = False
    connections = set()
    threads = set()
    lock = Lock()
    active_lock = Lock()

    def stop(_signum, _frame):
        nonlocal stopped
        stopped = True

    def serve(client, tag):
        remote = None
        try:
            with client, request_socket(control, tag, lock) as remote:
                with active_lock:
                    connections.add(remote)
                copy_stream(client, remote)
        except (OSError, RuntimeError):
            pass  # An unconfirmed connection closes; never reconnect or retry.
        finally:
            with active_lock:
                connections.discard(client)
                connections.discard(remote)

    signal.signal(signal.SIGTERM, stop)
    with ExitStack() as owned:
        owned.callback(control.close)
        listeners = {}
        for tag, address in LISTENERS.items():
            listener = owned.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
            listener.bind(address)
            listener.listen(MAX_ACTIVE)
            listeners[listener] = tag
        print("PASS: isolated relay listeners ready", flush=True)
        try:
            while not stopped:
                ready, _, _ = select.select(list(listeners), [], [], 0.2)
                threads = {thread for thread in threads if thread.is_alive()}
                for listener in ready:
                    client, _ = listener.accept()
                    if len(threads) >= MAX_ACTIVE:
                        client.close()
                        continue
                    with active_lock:
                        connections.add(client)
                    thread = Thread(target=serve, args=(client, listeners[listener]), daemon=True)
                    threads.add(thread)
                    thread.start()
        finally:
            with suppress(OSError):
                control.shutdown(socket.SHUT_RDWR)
            with active_lock:
                active = connections.copy()
            for client in active:
                with suppress(OSError):
                    client.shutdown(socket.SHUT_RDWR)
            deadline = monotonic() + 5
            for thread in threads:
                thread.join(timeout=max(0, deadline - monotonic()))
            require(not any(thread.is_alive() for thread in threads))


class IsolatedRelay:
    def __init__(self, namespace, targets, *, source_address=None):
        require(sys.platform == "linux" and os.geteuid() == 0)
        require(
            set(targets) == set(LISTENERS)
            and all(
                str(ipaddress.IPv4Address(address)) == address and 0 < port <= 65535
                for address, port in targets.values()
            )
        )
        self.namespace, self.targets, self.source_address = (
            str(namespace),
            targets.copy(),
            source_address,
        )
        self.parent = self.process = self.thread = None
        self.counts = dict.fromkeys(LISTENERS, 0)
        self.failed = False

    def _serve(self):
        try:
            for _ in range(MAX_CONNECTIONS):
                tag = self.parent.recv(2)
                if not tag:
                    return
                require(tag in self.targets)
                if self.counts[tag] >= TARGET_LIMITS[tag]:
                    self.parent.sendall(b"-")
                    self.failed = True
                    return
                self.counts[tag] += 1
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as remote:
                        remote.settimeout(1.5)
                        if self.source_address is not None:
                            remote.bind(self.source_address)
                        remote.connect(self.targets[tag])
                        descriptors = array.array("i", [remote.fileno()])
                        self.parent.sendmsg(
                            [b"+"], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, descriptors)]
                        )
                except OSError:
                    self.parent.sendall(b"-")
            self.failed = True  # A exhausted test window must refuse additional connections.
        except (OSError, RuntimeError):
            self.failed = True

    def __enter__(self):
        require(os.readlink(self.namespace) != os.readlink("/proc/self/ns/net"))
        self.parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        try:
            with child:
                self.process = subprocess.Popen(
                    (
                        "nsenter",
                        "--net=" + self.namespace,
                        sys.executable,
                        "-I",
                        "-B",
                        str(Path(__file__).resolve()),
                        "--inside",
                        self.namespace,
                        str(child.fileno()),
                    ),
                    pass_fds=(child.fileno(),),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8"},
                )
            self.thread = Thread(target=self._serve, daemon=True)
            self.thread.start()
            require(
                select.select([self.process.stdout], [], [], 6)[0]
                and self.process.stdout.readline() == b"PASS: isolated relay listeners ready\n"
            )
            print("PASS: isolated TCP descriptor relay ready", flush=True)
            return self
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.process is not None:
            if self.process.poll() is None:
                self.process.terminate()
                try:
                    self.process.wait(timeout=7)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=3)
            self.process.stdout.close()
        if self.parent is not None:
            with suppress(OSError):
                self.parent.shutdown(socket.SHUT_RDWR)
            self.parent.close()
        if self.thread is not None:
            self.thread.join(timeout=4)
            require(not self.thread.is_alive())
        if self.process is not None:
            require(self.process.returncode == 0)

    def __exit__(self, *_args):
        self.close()


if __name__ == "__main__":
    require(len(sys.argv) == 4 and sys.argv[1] == "--inside" and os.geteuid() == 0)
    namespace_child(sys.argv[2], int(sys.argv[3]))
