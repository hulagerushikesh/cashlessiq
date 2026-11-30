"""Synthetic TLS server for the opted-in, unrouted runner/SQL CI sandbox.

Only tests import this helper. The real transport and private-pipe worker remain
unchanged; the worker trusts this invocation's ephemeral CA and forbids DNS.
"""

import json
import socket
import ssl
import subprocess
from threading import Event, Thread


class SyntheticTLS:
    def __init__(self, directory, pin, body, reply, token, fault):
        self.directory, self.pin = directory, pin
        self.body, self.reply, self.token, self.fault = body, reply, token, fault
        self.connections, self.requests, self.handshake_failures = 0, 0, 0
        self.names, self.errors = [], []
        self.done, self.thread, self.listener = Event(), None, None
        self.idle = Event()
        self.idle.set()

    def __enter__(self):
        # Inspect this already-isolated namespace before binding a public-looking
        # IP. No route, DNS, proxy or socket redirection can reach a provider.
        for family in ("-4", "-6"):
            routes = self._run("ip", "-j", family, "route", "show").stdout
            assert json.loads(routes) == [], "fixture namespace has external routes"
        addresses = json.loads(self._run("ip", "-j", "address", "show").stdout)
        assert len(addresses) == 1 and addresses[0]["ifname"] == "lo"
        assert any(item.get("local") == self.pin.address_ipv4
                   for item in addresses[0]["addr_info"])
        ca, ca_key, cert, key, csr, extensions = (
            self.directory / name for name in ("ca.pem", "ca.key", "cert.pem", "key.pem",
                                               "request.csr", "extensions"))
        hostname = "wrong.example" if self.fault == "tls-hostname" else self.pin.hostname
        self._run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt",
                  "ec_paramgen_curve:P-256", "-nodes", "-keyout", str(ca_key), "-out", str(ca),
                  "-days", "1", "-subj", "/CN=Synthetic runner SQL TLS CA", "-addext",
                  "basicConstraints=critical,CA:TRUE", "-addext",
                  "keyUsage=critical,keyCertSign,cRLSign")
        self._run("openssl", "req", "-new", "-newkey", "ec", "-pkeyopt",
                  "ec_paramgen_curve:P-256", "-nodes", "-keyout", str(key), "-out", str(csr),
                  "-subj", "/CN=Synthetic runner SQL TLS server")
        extensions.write_text("basicConstraints=critical,CA:FALSE\n"
                              "keyUsage=critical,digitalSignature\n"
                              "extendedKeyUsage=serverAuth\nsubjectKeyIdentifier=hash\n"
                              "authorityKeyIdentifier=keyid,issuer\nsubjectAltName=DNS:" + hostname)
        self._run("openssl", "x509", "-req", "-in", str(csr), "-CA", str(ca), "-CAkey",
                  str(ca_key), "-set_serial", "1", "-days", "1", "-extfile", str(extensions),
                  "-out", str(cert))
        for private in (ca_key, key):
            private.chmod(0o600)
        self.ca = ca.read_text()  # Public test trust root, never a real credential.
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(cert, key)
        self.context.set_servername_callback(
            lambda _socket, name, _context: self.names.append(name))
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.listener.settimeout(0.2)
            self.listener.bind((self.pin.address_ipv4, 443))
            self.listener.listen(4)
            self.thread = Thread(target=self._serve, name="synthetic-runner-tls")
            self.thread.start()
        except BaseException:
            self.listener.close()
            raise
        return self

    @staticmethod
    def _run(*argv):
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
        assert result.returncode == 0, "synthetic TLS fixture setup failed (redacted)"
        return result

    def worker_prelude(self):
        # No exchange/connect/send/receive substitution: the actual worker does
        # its original private-pipe decode, pinned TCP, TLS, POST and framing.
        return f"""
import os,sys,socket,ssl
from ciq_api import agent_https_transport as transport
def no_dns(*args,**kwargs):
    raise AssertionError('synthetic pinned TLS must not resolve')
socket.getaddrinfo=no_dns
socket.gethostbyname=no_dns
def context():
    value=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    value.minimum_version=ssl.TLSVersion.TLSv1_2
    if {self.fault != 'tls-untrusted'!r}:
        value.load_verify_locations(cadata={self.ca!r})
    return value
transport._tls_context=context
assert os.getresuid()==(53004,)*3 and not os.getgroups()
"""

    def worker_code(self):
        return self.worker_prelude() + """
from ciq_api.agent_https_worker import main
sys.argv=['prepared-worker-fixture']
os._exit(main())
"""

    def _serve(self):
        while not self.done.is_set():
            try:
                peer, _ = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                if not self.done.is_set():
                    self.errors.append("accept")
                return
            self.connections += 1
            self.idle.clear()
            try:
                with peer:
                    peer.settimeout(2)
                    with self.context.wrap_socket(peer, server_side=True) as secured:
                        self._exchange(secured)
            except ssl.SSLError:
                self.handshake_failures += 1
                if self.fault not in ("tls-hostname", "tls-untrusted"):
                    self.errors.append("unexpected-tls-failure")
            except Exception:
                self.errors.append("exchange")  # Never echo request/token/SSL diagnostics.
            finally:
                self.idle.set()

    def _exchange(self, secured):
        request = b""
        while b"\r\n\r\n" not in request:
            chunk = secured.recv(4096)
            assert chunk and len(request) + len(chunk) <= 32_768
            request += chunk
        headers, body = request.split(b"\r\n\r\n", 1)
        lines = headers.split(b"\r\n")
        assert lines.pop(0) == b"POST /api/v2/cortex/agent:run HTTP/1.1"
        values = {}
        for line in lines:
            name, value = line.split(b":", 1)
            name = name.lower()
            assert name not in values
            values[name] = value.strip()
        assert values[b"host"] == self.pin.hostname.encode()
        assert values[b"authorization"] == b"Bearer " + self.token.encode()
        assert values[b"x-snowflake-authorization-token-type"] == b"PROGRAMMATIC_ACCESS_TOKEN"
        assert values[b"content-type"] == b"application/json"
        assert values[b"content-length"] == str(len(self.body)).encode()
        while len(body) < len(self.body):
            chunk = secured.recv(min(4096, len(self.body) + 1 - len(body)))
            assert chunk
            body += chunk
        assert body == self.body
        self.requests += 1
        code = b"503 Unavailable" if self.fault == "http-error" else b"200 OK"
        reply = self.reply[:1] if self.fault == "truncated-response" else self.reply
        secured.sendall(b"HTTP/1.1 " + code + b"\r\nContent-Type: application/json\r\n"
                        + b"Content-Length: " + str(len(self.reply)).encode()
                        + b"\r\nConnection: close\r\n\r\n" + reply)

    def __exit__(self, *_exc):
        self.done.set()
        self.listener.close()
        self.thread.join(timeout=3)
        assert not self.thread.is_alive(), "synthetic TLS fixture cleanup timed out"
