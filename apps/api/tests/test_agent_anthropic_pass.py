"""The no-stored-key step, against local canned servers. No real identity, pass or network."""

import base64
import json
import ssl
import threading
import time
from contextlib import contextmanager, suppress
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ciq_api import agent_anthropic_pass as source
from ciq_api.agent_https_transport import SinglePostHTTPS

NOW = 1_800_000_000
PASS = "sk-ant-oat01-DUMMY-canned-pass-only"
REFUSED = r"^anthropic_pass_unavailable$"
EMAIL = "ciq-preview-runtime@cashlessiq-dev-rush.iam.gserviceaccount.com"
SUBJECT = "100000000000000000001"
ACCESS = {
    "organization_id": "00000000-0000-4000-8000-000000000000",
    "federation_rule_id": "fdrl_DUMMY", "service_account_id": "svac_DUMMY",
    "workspace_id": "wrkspc_DUMMY", "google_email": EMAIL, "google_subject": SUBJECT,
    "instance_name": "ciq-private-test",
}
REPLY = {"access_token": PASS, "token_type": "Bearer", "expires_in": 600,
         "scope": "workspace:inference"}


def part(value):
    raw = value if isinstance(value, bytes) else json.dumps(value).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def statement(server=None, algorithm="RS256", **changes):
    claims = {
        "iss": "https://accounts.google.com", "aud": "https://api.anthropic.com",
        "sub": SUBJECT, "azp": SUBJECT, "email": EMAIL, "email_verified": True,
        "iat": NOW, "exp": NOW + 3600,
        "google": {"compute_engine": {"project_id": "cashlessiq-dev-rush",
                                      "instance_name": "ciq-private-test", **(server or {})}},
        **changes}
    claims = {key: value for key, value in claims.items() if value is not None}
    return ".".join((part({"alg": algorithm, "kid": "k"}), part(claims), part(b"DUMMY")))


class Canned:
    def __init__(self):
        self.requests = []
        self.google = (200, {"Metadata-Flavor": "Google", "Content-Type": "text/html"},
                       statement())
        self.anthropic = (200, {"Content-Type": "application/json"}, json.dumps(REPLY))
        self.drip = None
        self.short = None
        self.chunked = False

    def reply(self, **changes):
        document = {**REPLY, **changes}
        self.anthropic = (200, {"Content-Type": "application/json"}, json.dumps(
            {key: value for key, value in document.items() if value is not None}))

    def paths(self):
        return [request["path"].split("?")[0] for request in self.requests]


@contextmanager
def serving(canned):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def answer(self):
            size = int(self.headers.get("Content-Length") or 0)
            name = "google" if self.command == "GET" else "anthropic"
            canned.requests.append({
                "name": name, "method": self.command, "path": self.path,
                "headers": dict(self.headers), "body": self.rfile.read(size)})
            status, headers, body = getattr(canned, name)
            body = body.encode()
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            self.close_connection = True
            extra = 1 if canned.short == name else 0
            if canned.chunked and name == "anthropic":
                self.send_header("Transfer-Encoding", "chunked")
                body = b"%x\r\n%s\r\n0\r\n\r\n" % (len(body), body)
            else:
                self.send_header("Content-Length", str(len(body) + extra))
            self.end_headers()
            if canned.drip == name:
                for byte in body:
                    self.wfile.write(bytes([byte]))
                    self.wfile.flush()
                    time.sleep(0.05)
            else:
                self.wfile.write(body)

        do_GET = do_POST = answer

        def log_message(self, *_):
            pass

        def handle(self):
            with suppress(BrokenPipeError, ConnectionResetError):
                super().handle()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.fixture
def canned(monkeypatch):
    answers = Canned()
    with serving(answers) as port:
        def local(timeout):
            return HTTPConnection("127.0.0.1", port, timeout=timeout)
        monkeypatch.setattr(source, "_metadata_connection", local)
        monkeypatch.setattr(source, "_anthropic_connection", local)
        monkeypatch.setattr(source, "_protected_step", lambda: None)
        yield answers


def ask(**changes):
    return source.anthropic_pass(source.AnthropicAccess(**{**ACCESS, **changes}),
                                 clock=lambda: NOW + 0.9)


def test_one_statement_is_exchanged_for_one_short_pass(canned):
    answer = ask()
    assert answer.token.get_secret_value() == PASS and answer.expires_at == NOW + 600
    assert PASS not in repr(answer) and PASS not in str(answer)
    google, anthropic = canned.requests
    assert google["method"] == "GET" and google["path"] == (
        "/computeMetadata/v1/instance/service-accounts/default/identity"
        "?audience=https://api.anthropic.com&format=full")
    assert google["headers"]["Metadata-Flavor"] == "Google"
    assert anthropic["method"] == "POST" and anthropic["path"] == "/v1/oauth/token"
    assert "Authorization" not in anthropic["headers"]
    assert anthropic["headers"]["Content-Type"] == "application/json"
    assert json.loads(anthropic["body"]) == {
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": statement(), "organization_id": ACCESS["organization_id"],
        "federation_rule_id": "fdrl_DUMMY", "service_account_id": "svac_DUMMY",
        "workspace_id": "wrkspc_DUMMY"}


def test_the_connection_accepts_the_pass(canned):
    SinglePostHTTPS(hostname="api.anthropic.com", token=ask().token.get_secret_value(),
                    request_sha256="0" * 64)


@pytest.mark.parametrize("changes", [
    {"iss": "https://accounts.example.com"}, {"aud": "https://api.example.com"},
    {"aud": ["https://api.anthropic.com"]}, {"sub": "100000000000000000002"},
    {"email": "ciq-preview-builder@cashlessiq-dev-rush.iam.gserviceaccount.com"},
    {"email": None}, {"email_verified": False}, {"email_verified": "true"},
    {"server": {"instance_name": "ciq-history-test"}},
    {"server": {"project_id": "momentbacktracking"}}, {"google": None}, {"google": {}},
    {"algorithm": "none"}, {"algorithm": "HS256"},
    {"exp": NOW - 1}, {"exp": NOW + 60}, {"exp": NOW + 7200}, {"exp": None},
    {"exp": float(NOW + 3600)}, {"iat": NOW + 300}, {"iat": None},
])
def test_a_wrong_or_doubtful_server_is_refused_before_anthropic_is_contacted(canned, changes):
    canned.google = (*canned.google[:2], statement(**changes))
    with pytest.raises(ValueError, match=REFUSED):
        ask()
    assert [request["name"] for request in canned.requests] == ["google"]


@pytest.mark.parametrize("google", [
    (403, {"Metadata-Flavor": "Google"}, statement()),
    (302, {"Metadata-Flavor": "Google", "Location": "http://127.0.0.1/"}, statement()),
    (200, {}, statement()),  # Something other than Google answered.
    (200, {"Metadata-Flavor": "Google"}, ""),
    (200, {"Metadata-Flavor": "Google"}, "not-a-statement"),
    (200, {"Metadata-Flavor": "Google"}, statement() + "\n"),
    (200, {"Metadata-Flavor": "Google"}, "a.b.c"),
    (200, {"Metadata-Flavor": "Google"}, statement(padding="x" * 20_000)),
])
def test_a_bad_google_reply_is_refused_once(canned, google):
    canned.google = google
    with pytest.raises(ValueError, match=REFUSED):
        ask()
    assert len(canned.requests) == 1


@pytest.mark.parametrize("changes", [
    {"expires_in": 601}, {"expires_in": 59}, {"expires_in": "600"}, {"expires_in": True},
    {"expires_in": None}, {"scope": "workspace:developer"}, {"scope": "org:admin"},
    {"scope": None}, {"token_type": "bearer"}, {"refresh_token": "DUMMY"},
    {"access_token": "sk-ant-api03-DUMMY-ordinary-key"}, {"access_token": PASS + "\r\nX: y"},
    {"access_token": None}, {"access_token": 7},
])
def test_an_unexpected_pass_is_refused_and_not_asked_for_again(canned, changes):
    canned.reply(**changes)
    with pytest.raises(ValueError, match=REFUSED):
        ask()
    assert len(canned.requests) == 2


@pytest.mark.parametrize("anthropic", [
    (401, {"Content-Type": "application/json"}, '{"error":{"message":"SECRET-detail"}}'),
    (500, {"Content-Type": "application/json"}, json.dumps(REPLY)),
    (307, {"Content-Type": "application/json", "Location": "/other"}, json.dumps(REPLY)),
    (200, {"Content-Type": "text/html"}, json.dumps(REPLY)),
    (200, {"Content-Type": "application/json"}, "garbled"),
    (200, {"Content-Type": "application/json"}, json.dumps([REPLY])),
    (200, {"Content-Type": "application/json"},
     json.dumps(REPLY)[:-1] + ', "scope": "workspace:inference"}'),
    (200, {"Content-Type": "application/json"}, json.dumps(REPLY) + " " * 20_000),
])
def test_a_bad_anthropic_reply_is_refused_without_retry_or_detail(canned, anthropic):
    canned.anthropic = anthropic
    with pytest.raises(ValueError, match=REFUSED) as caught:
        ask()
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    assert canned.paths()[1:] == ["/v1/oauth/token"]


def test_a_reply_without_a_stated_length_has_the_same_size_limit(canned):
    canned.chunked = True
    assert ask().token.get_secret_value() == PASS
    canned.anthropic = (*canned.anthropic[:2], json.dumps(REPLY) + " " * 20_000)
    with pytest.raises(ValueError, match=REFUSED):
        ask()


@pytest.mark.parametrize("name", ["google", "anthropic"])
def test_a_cut_short_reply_is_refused(canned, name):
    canned.short = name
    with pytest.raises(ValueError, match=REFUSED):
        ask()


@pytest.mark.parametrize("name", ["google", "anthropic"])
def test_a_reply_that_trickles_in_is_cut_off(canned, monkeypatch, name):
    # Each byte arrives quickly, so only a limit on the whole call can stop this.
    monkeypatch.setattr(source, "METADATA_SECONDS", 0.5)
    monkeypatch.setattr(source, "EXCHANGE_SECONDS", 0.5)
    canned.drip = name
    started = time.monotonic()
    with pytest.raises(ValueError, match=REFUSED):
        ask()
    assert time.monotonic() - started < 2


@pytest.mark.parametrize("name,value", [
    ("organization_id", "my-organization"), ("federation_rule_id", "svac_DUMMY"),
    ("service_account_id", "fdrl_DUMMY"), ("workspace_id", "default"), ("workspace_id", None),
    ("google_email", "123-compute@developer.gserviceaccount.com"),
    ("google_email", "someone@example.com"), ("google_subject", "1*"),
    ("google_subject", int(SUBJECT)), ("instance_name", ""), ("instance_name", "a\n"),
])
def test_unreviewed_identifiers_are_refused(name, value):
    with pytest.raises(ValueError, match=REFUSED):
        source.AnthropicAccess(**{**ACCESS, name: value})


@pytest.mark.parametrize("platform,user,group", [
    ("darwin", (0, 0, 0), (0, 0, 0)), ("linux", (1000, 1000, 1000), (0, 0, 0)),
    ("linux", (0, 0, 1000), (0, 0, 0)), ("linux", (0, 0, 0), (1000, 0, 0)),
])
def test_only_the_protected_root_step_may_ask(monkeypatch, platform, user, group):
    asked = []
    monkeypatch.setattr(source, "_metadata_connection", asked.append)
    monkeypatch.setattr(source.sys, "platform", platform)
    monkeypatch.setattr(source.os, "getresuid", lambda: user, raising=False)
    monkeypatch.setattr(source.os, "getresgid", lambda: group, raising=False)
    with pytest.raises(ValueError, match=REFUSED):
        source._protected_step()
    with pytest.raises(ValueError, match=REFUSED):
        ask()
    assert asked == []  # Refused before any connection.


def test_root_on_linux_passes_the_check(monkeypatch):
    monkeypatch.setattr(source.sys, "platform", "linux")
    monkeypatch.setattr(source.os, "getresuid", lambda: (0, 0, 0), raising=False)
    monkeypatch.setattr(source.os, "getresgid", lambda: (0, 0, 0), raising=False)
    source._protected_step()


def test_addresses_are_fixed_and_anthropic_is_verified(monkeypatch):
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("GCE_METADATA_HOST", "127.0.0.1")
    google, anthropic = source._metadata_connection(1), source._anthropic_connection(1)
    assert (google.host, google.port) == ("169.254.169.254", 80)
    assert (anthropic.host, anthropic.port) == ("api.anthropic.com", 443)
    assert anthropic._context.verify_mode == ssl.CERT_REQUIRED
    assert anthropic._context.check_hostname


def test_stopping_the_program_is_not_swallowed(canned, monkeypatch):
    def stop(_timeout):
        raise KeyboardInterrupt
    monkeypatch.setattr(source, "_metadata_connection", stop)
    with pytest.raises(KeyboardInterrupt):
        ask()


def test_only_the_protected_handoff_uses_it():
    from pathlib import Path

    root = Path(__file__).resolve().parents[3]
    users = [path for folder in ("apps/api/src", "scripts", "deploy")
             for path in (root / folder).rglob("*")
             if path.suffix in {".py", ".sh", ".service", ".example", ".yml", ".toml"}
             and path.name != "agent_anthropic_pass.py"
             and "agent_anthropic_pass" in path.read_text(errors="ignore")]
    # The disposable rehearsal only names the identifiers; it never asks for a pass itself.
    rehearsal = root / "scripts/test_agent_installed_pair.py"
    assert "anthropic_pass(" not in rehearsal.read_text()
    assert sorted(path.name for path in users) == [
        "agent_installed_operator.py", rehearsal.name]
