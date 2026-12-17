"""Disposable Linux CI: opaque end-to-end TLS through a loopback-only relay."""

import os
import socket
import ssl
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from threading import Thread
from time import monotonic, sleep

from scripts.agent_test_tcp_relay import HISTORY_IP, PROVIDER_IP, IsolatedRelay
from scripts.test_agent_single_call_cgroup import guard


def run(*args):
    return subprocess.check_output(args, timeout=8)


def main():
    guard()
    assert os.environ.get("CIQ_AGENT_RELAY_TEST") == "1"
    with ExitStack() as owned:
        directory = Path(owned.enter_context(tempfile.TemporaryDirectory(prefix="ciq-relay-")))
        cert, key = directory / "cert.pem", directory / "key.pem"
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
            "/CN=fixture.test",
            "-addext",
            "subjectAltName=DNS:fixture.test",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        )
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(cert, key)
        listener = owned.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
        listener.bind(("127.0.0.1", 0))
        listener.listen(4)
        listener.settimeout(5)
        observed = []

        def server():
            for _ in range(4):
                peer, _ = listener.accept()
                try:
                    with server_context.wrap_socket(peer, server_side=True) as tls:
                        assert tls.recv(64) == b"synthetic relay probe"
                        observed.append("authenticated")
                        tls.sendall(b"fixture response")
                except ssl.SSLError:
                    observed.append("TLS refused")
                finally:
                    peer.close()

        hold = subprocess.Popen(("unshare", "--net", "sleep", "90"), stdin=subprocess.DEVNULL)
        owned.callback(hold.wait, 5)
        owned.callback(hold.terminate)
        namespace = f"/proc/{hold.pid}/ns/net"
        deadline = monotonic() + 4
        while os.readlink(namespace) == os.readlink("/proc/self/ns/net"):
            assert monotonic() < deadline
            sleep(0.02)
        enter = ("nsenter", "--net=" + namespace)
        run(*enter, "ip", "link", "set", "lo", "up")
        for address in (HISTORY_IP, PROVIDER_IP):
            run(*enter, "ip", "address", "add", address + "/32", "dev", "lo")

        worker = Thread(target=server, daemon=True)
        worker.start()
        with IsolatedRelay(
            namespace, dict.fromkeys((b"h", b"i", b"g"), listener.getsockname())
        ) as relay:
            child = r"""
import socket, ssl, sys
from pathlib import Path
assert set(name for _, name in socket.if_nameindex()) == {'lo'}
assert not Path('/proc/net/route').read_text().splitlines()[1:]
context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
context.load_verify_locations(sys.argv[1])
for address, port in [('10.42.0.3',5432),('127.0.0.2',443),('127.0.0.3',443)]:
    with socket.create_connection((address,port),timeout=2) as raw:
        with context.wrap_socket(raw, server_hostname='fixture.test') as tls:
            tls.sendall(b'synthetic relay probe')
            assert tls.recv(64) == b'fixture response'
try:
    with socket.create_connection(('127.0.0.2',443),timeout=2) as raw:
        with context.wrap_socket(raw, server_hostname='wrong.test'):
            raise AssertionError('wrong hostname admitted')
except ssl.SSLCertVerificationError:
    pass
for endpoint in [('169.254.169.254',80),('8.8.8.8',443),('1.1.1.1',443)]:
    try:
        socket.create_connection(endpoint,timeout=.4)
    except OSError:
        continue
    raise AssertionError('unselected endpoint reachable')
"""
            run(*enter, sys.executable, "-I", "-B", "-c", child, str(cert))
            assert relay.counts == {b"h": 1, b"i": 2, b"g": 1}
        worker.join(timeout=5)
        assert not worker.is_alive() and observed == ["authenticated"] * 3 + ["TLS refused"]
        assert hold.poll() is None
    print("PASS: exact three TLS relays, wrong hostname, no external route, original relay retired")


if __name__ == "__main__":
    main()
