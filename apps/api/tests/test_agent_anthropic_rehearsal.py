"""The online rehearsal's canned replies, checked against the real pass and answer steps."""

import hashlib
import json
import socket
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest
from test_agent_contracts import capture, context

from ciq_api import agent_anthropic_pass as passes
from ciq_api import agent_installed_operator as operator
from ciq_api.agent_contracts import AgentContractError
from ciq_api.agent_one_shot import ANTHROPIC_PROFILE, BRIEF_PROFILES
from ciq_api.agent_single_call_response import decode_single_call_final


@pytest.fixture
def scripts(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[3]))
    from scripts import agent_test_anthropic_access, agent_test_clinical

    return agent_test_anthropic_access, agent_test_clinical


@contextmanager
def anthropic_server(fixture, events, control):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            assert self.path == "/v1/oauth/token"
            events.append("provider-tls")  # The rehearsal records this at the TLS greeting.
            fixture.reply_to_exchange(self, events, control)

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        thread.join(3)
        server.server_close()


def local(host, default_port, actual_port):
    """The real request with its real names, delivered to a server in this test."""
    class Local(HTTPConnection):
        def connect(self):
            self.sock = socket.create_connection(("127.0.0.1", actual_port), timeout=2)

    Local.default_port = default_port
    return lambda timeout: Local(host, default_port, timeout=timeout)


@pytest.fixture
def journey(scripts, monkeypatch):
    fixture, clinical = scripts
    events, control, snapshot = [], {}, capture()
    monkeypatch.setattr(clinical, "REQUEST", snapshot.binding.request_id)
    identity = operator.access_sha256(passes.AnthropicAccess(**fixture.ACCESS))
    _, pin, body, response = clinical.material(snapshot, "a" * 64, identity, anthropic=True)
    monkeypatch.setattr(passes, "_protected_step", lambda: None)
    with (
        fixture.metadata_server(events, control, lambda *_: None, bind=("127.0.0.1", 0)) as google,
        anthropic_server(fixture, events, control) as port,
    ):
        monkeypatch.setattr(passes, "_metadata_connection",
                            local(fixture.METADATA_ADDRESS, 80, google.server_address[1]))
        monkeypatch.setattr(passes, "_anthropic_connection",
                            local("api.anthropic.com", 443, port))

        def start(changed):
            return operator.with_provider_token({
                "pin_sha256": hashlib.sha256(pin.canonical().encode()).hexdigest(),
                "enrollment_sha256": "e" * 64, "credentials": {},
                "material": {"custody": {"pin": json.loads(pin.canonical())}, **changed}})

        yield fixture, events, control, start, (snapshot, pin, body, response)


def test_the_canned_replies_give_one_pass_each_time(journey):
    fixture, events, _, start, _ = journey
    for count in (1, 2):
        answer = start({"anthropic_access": fixture.ACCESS})
        assert answer["material"]["provider_token"] == fixture.PASS
        assert events == fixture.EXCHANGE_EVENTS * count


def test_every_canned_refusal_stops_exactly_where_the_rehearsal_expects(journey):
    fixture, events, control, start, _ = journey
    assert len(fixture.REFUSALS) == 6
    for name, (changed, settings, expected) in fixture.REFUSALS.items():
        events.clear()
        control.clear()
        control.update(settings)
        with pytest.raises((ValueError, RuntimeError)):
            start(changed)
        assert events == expected, name


def test_the_canned_answer_is_accepted_only_for_a_marked_claim(journey):
    _, _, _, _, (snapshot, pin, body, response) = journey
    assert pin.hostname == "api.anthropic.com" and json.loads(body)["model"] == "claude-haiku-5-5"
    raw = response.encode()
    final = decode_single_call_final(
        snapshot, context(snapshot, synthetic_data=True), pin.operation_id, raw,
        profile=ANTHROPIC_PROFILE)
    assert final.candidate.run_id == pin.operation_id
    with pytest.raises(AgentContractError):
        decode_single_call_final(
            snapshot, context(snapshot), pin.operation_id, raw, profile=ANTHROPIC_PROFILE)


def test_the_handoff_input_fits_the_rehearsals_private_pipe(journey):
    fixture, _, _, _, (_, pin, _, _) = journey
    custody = {"protocol": "ciq-single-call-custody-v1", "database": "d" * 39,
               "database_oid": 2**32, "login": "l" * 39, "login_oid": 2**32, "password": "p" * 64,
               "pin": json.loads(pin.canonical())}
    payload = {"pin_sha256": "a" * 64, "enrollment_sha256": "a" * 64,
               "credentials": {"expires_at": 2**31, "passwords": ["DUMMY-offline-" + "x" * 32] * 3,
                               "delegation_token": "DUMMY-offline-delegation-token"},
               "material": {"custody": custody, "anthropic_access": fixture.ACCESS}}
    assert len(json.dumps(payload)) < 4096  # Linux PIPE_BUF.


def test_the_database_step_names_every_provider_that_reports_token_counts():
    # The first online rehearsal found a complete answer refused here, because it had counts.
    package = Path(__file__).resolve().parents[3] / "deploy/agent-controller/single-call.sql"
    for name in BRIEF_PROFILES:
        assert f"WHEN '{name}' THEN {{calls}}._counted(reported)" in package.read_text()
