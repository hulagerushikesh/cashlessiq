"""Amazon India connection rehearsed with canned replies; no provider or credential."""

import hashlib
import json
import socket
import time
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from threading import Thread
from uuid import uuid4

import pytest
from single_call_fixtures import call_material
from test_agent_contracts import POLICY, candidate, capture, context
from test_agent_https_transport import response_wire
from test_agent_single_call_custody import (  # noqa: F401
    assembly,
    denied,
    single_call_material,
)

from ciq_api import agent_https_transport as transport
from ciq_api.agent_contracts import AgentContractError, canonical_json
from ciq_api.agent_one_shot import (
    BEDROCK_INDIA_PROFILE,
    SYSTEM_INSTRUCTIONS,
    CapturedOneShotConfig,
    prepare_captured_one_shot,
    profile_matches_host,
)
from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_response import (
    ERROR,
    decode_single_call_final,
    inspect_single_call_response,
)

HOST = "bedrock-runtime.ap-south-1.amazonaws.com"
MODEL = "in.anthropic.claude-haiku-5-5"
TOKEN = "DUMMY-only+private/token=="
CONFIG = CapturedOneShotConfig(
    profile=BEDROCK_INDIA_PROFILE, model=MODEL, seconds=8, tokens=4096,
)


def message(snapshot, operation, **changes):
    return {
        "id": "msg_bdrk_synthetic", "type": "message", "role": "assistant",
        "model": "claude-haiku-5-5", "stop_reason": "end_turn", "stop_sequence": None,
        "content": [{"type": "text", "text": canonical_json(candidate(snapshot, operation))}],
        "usage": {"input_tokens": 4000, "output_tokens": 1500, "cache_read_input_tokens": 0},
    } | changes


def encoded(value):
    return canonical_json(value).encode()


def decode(snapshot, operation, raw):
    return decode_single_call_final(
        snapshot, context(snapshot), operation, raw, profile=BEDROCK_INDIA_PROFILE,
    )


def observe(raw):
    return inspect_single_call_response(raw, profile=BEDROCK_INDIA_PROFILE)


@pytest.mark.parametrize("index", range(len(POLICY["examples"])))
def test_every_golden_claim_has_a_complete_request_and_accepts_only_its_own_answer(index):
    snapshot, operation = capture(index), uuid4()
    request = prepare_captured_one_shot(snapshot, context(snapshot), operation, CONFIG)
    sent = json.loads(request.body_json)
    assert request.profile == BEDROCK_INDIA_PROFILE
    assert set(sent) == {"anthropic_version", "max_tokens", "system", "thinking",
                         "output_config", "messages"}
    assert sent["anthropic_version"] == "bedrock-2023-05-31" and sent["max_tokens"] == 4096
    assert sent["system"].startswith(SYSTEM_INSTRUCTIONS)
    assert len(sent["messages"]) == 1 and sent["messages"][0]["role"] == "user"
    # Both providers receive exactly the same clinical observations.
    cortex = prepare_captured_one_shot(
        snapshot, context(snapshot), operation,
        CapturedOneShotConfig(model="reviewed-test-model-v1", seconds=8, tokens=4096),
    )
    ours, theirs = (json.loads(json.loads(item.body_json)["messages"][0]["content"][0]["text"])
                    for item in (request, cortex))
    assert ours.pop("profile") == BEDROCK_INDIA_PROFILE and theirs.pop("profile")
    assert ours == theirs
    raw = encoded(message(snapshot, operation))
    final = decode(snapshot, operation, raw)
    assert final.candidate.payable_inr == POLICY["examples"][index]["expected_payable_inr"]
    assert final.observation.provider_run_id == "msg_bdrk_synthetic"
    assert final.observation.reported_usage.input_tokens == 4000
    assert final.observation.reported_usage.output_tokens == 1500
    with pytest.raises(AgentContractError, match=f"^{ERROR}$"):
        decode(snapshot, uuid4(), raw)


def test_configuration_pins_model_and_every_limit_including_the_unsent_time_limit():
    snapshot, operation = capture(), uuid4()

    def prepare(config):
        return prepare_captured_one_shot(snapshot, context(snapshot), operation, config)

    first = prepare(CONFIG)
    slower = prepare(CONFIG.model_copy(update={"seconds": 7}))
    assert first.config_digest != slower.config_digest
    assert first.request_digest == slower.request_digest
    assert prepare(CONFIG.model_copy(update={"tokens": 2048})).config_digest != first.config_digest
    for model in ("global.anthropic.claude-haiku-5-5", "anthropic.claude-haiku-5-5",
                  "in.anthropic.claude-sonnet-5", "auto"):
        with pytest.raises(AgentContractError, match=r"^captured_one_shot_unavailable$"):
            prepare(CONFIG.model_copy(update={"model": model}))


@pytest.mark.parametrize("host", [
    "bedrock-runtime.us-east-1.amazonaws.com", "bedrock-runtime.ap-southeast-1.amazonaws.com",
    "bedrock-mantle.ap-south-1.api.aws", "bedrock.ap-south-1.amazonaws.com",
    "x." + HOST, HOST + ".attacker.com", HOST + ".", HOST.upper(), "amazonaws.com",
])
def test_only_the_exact_mumbai_address_is_accepted(host):
    transport.SinglePostHTTPS(hostname=HOST, token=TOKEN, request_sha256="a" * 64)
    with pytest.raises(ValueError, match=f"^{transport.ERROR}$"):
        transport.SinglePostHTTPS(hostname=host, token=TOKEN, request_sha256="a" * 64)


@pytest.mark.parametrize("stop,content", [
    ("refusal", []), ("refusal", None), ("max_tokens", None), ("tool_use", None),
    ("model_context_window_exceeded", None), ("future_reason", None),
])
def test_refused_or_cut_off_answer_is_recorded_but_never_used(stop, content):
    snapshot, operation = capture(), uuid4()
    value = message(snapshot, operation, stop_reason=stop)
    if content is not None:
        value["content"] = content
    raw = encoded(value)
    # The work may be charged, so its size is retained even without an answer.
    assert observe(raw).reported_usage.output_tokens == 1500
    with pytest.raises(AgentContractError, match=f"^{ERROR}$"):
        decode(snapshot, operation, raw)


def test_thinking_is_ignored_and_never_searched_for_an_answer():
    snapshot, operation = capture(), uuid4()
    answer = message(snapshot, operation)["content"]
    thinking = {"type": "thinking", "thinking": "", "signature": "opaque"}
    raw = encoded(message(snapshot, operation, content=[thinking, *answer]))
    assert decode(snapshot, operation, raw).candidate.run_id == operation
    hidden = {"type": "thinking", "thinking": answer[0]["text"], "signature": "opaque"}
    for content in ([hidden], [*answer, *answer], [*answer, {"type": "tool_use", "name": "x"}],
                    [{"type": "text"}], [{"type": "text", "text": "```json\n{}\n```"}]):
        with pytest.raises(AgentContractError, match=f"^{ERROR}$"):
            decode(snapshot, operation, encoded(message(snapshot, operation, content=content)))


@pytest.mark.parametrize("change", ["money", "citation", "invented-clause", "extra", "prose"])
def test_altered_answers_are_refused(change):
    snapshot, operation = capture(), uuid4()
    value = message(snapshot, operation)
    answer = json.loads(value["content"][0]["text"])
    if change == "money":
        answer["payable_inr"] = 1
    elif change == "citation":
        answer["citations"][0]["source_digest"] = "0" * 64
    elif change == "invented-clause":
        answer["citations"].append({"kind": "clause", "source_id": "MADE-UP",
                                    "source_digest": "0" * 64})
    elif change == "extra":
        answer["decision"] = "DENY"
    text = canonical_json(answer)
    value["content"][0]["text"] = "Here is the JSON: " + text if change == "prose" else text
    with pytest.raises(AgentContractError, match=f"^{ERROR}$"):
        decode(snapshot, operation, encoded(value))


@pytest.mark.parametrize("fault", [
    "model", "role", "type", "id", "id-control", "usage-missing", "usage-text", "usage-bool",
    "usage-negative", "duplicate", "trailing", "truncated", "utf8", "html", "empty", "oversize",
    "error-body", "nan", "cortex",
])
def test_garbled_or_unexpected_reply_is_not_even_recorded(fault):
    snapshot, operation = capture(), uuid4()
    changes = {
        "model": {"model": "claude-haiku-4-5"}, "role": {"role": "user"},
        "type": {"type": "error"}, "id": {"id": ""}, "id-control": {"id": "bad\nid"},
        "usage-missing": {"usage": {"input_tokens": 1}},
        "usage-text": {"usage": {"input_tokens": "1", "output_tokens": 1}},
        "usage-bool": {"usage": {"input_tokens": True, "output_tokens": 1}},
        "usage-negative": {"usage": {"input_tokens": -1, "output_tokens": 1}},
    }.get(fault, {})
    raw = encoded(message(snapshot, operation, **changes))
    raw = {
        "duplicate": b'{"model":"claude-haiku-5-5",' + raw[1:], "trailing": raw + b"{}",
        "truncated": raw[:-20], "utf8": b"\xff" + raw, "html": b"<html>busy</html>", "empty": b"",
        "oversize": b" " * 384_001, "error-body": b'{"message":"PRIVATE provider detail"}',
        "nan": raw[:-1] + b',"x":NaN}',
        "cortex": encoded({"role": "assistant", "status": "completed",
                           "content": [{"type": "text", "text": "{}"}],
                           "metadata": {"run_id": "x"}}),
    }.get(fault, raw)
    with pytest.raises(AgentContractError, match=f"^{ERROR}$") as caught:
        observe(raw)
    assert caught.value.__suppress_context__


def test_replies_are_read_only_in_their_own_providers_format():
    snapshot, operation = capture(), uuid4()
    raw = encoded(message(snapshot, operation))
    for profile in ("captured-one-shot-v1", "unknown", None):
        with pytest.raises(AgentContractError, match=f"^{ERROR}$"):
            inspect_single_call_response(raw, profile=profile)


class CannedAmazon:
    """Loopback server speaking plain HTTP; the test bypasses only TCP and TLS.

    Real certificate checks for this same transport class are covered in
    test_agent_https_transport.
    """

    def __init__(self, monkeypatch, reply, *, delay=0.0):
        self.reply, self.delay, self.requests = reply, delay, []
        self.client, self.server = socket.socketpair()
        self.server.settimeout(3)
        owner = self

        def connect(connection):
            assert (connection.host, connection._address, connection.port) == (HOST, "1.1.1.1", 443)
            connection.sock = owner.client

        monkeypatch.setattr(transport._PinnedConnection, "connect", connect)
        monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: pytest.fail("no DNS"))
        self.thread = Thread(target=self._serve)
        self.thread.start()

    def _serve(self):
        with self.server:
            raw = b""
            while b"\r\n\r\n" not in raw:
                raw += self.server.recv(65_536)
            head, body = raw.split(b"\r\n\r\n", 1)
            size = next(int(line.split(b":")[1]) for line in head.split(b"\r\n")
                        if line.lower().startswith(b"content-length:"))
            while len(body) < size:
                body += self.server.recv(65_536)
            self.requests.append((head, body))
            time.sleep(self.delay)
            with suppress(OSError):  # A timed-out client has already gone.
                self.server.sendall(self.reply)

    def finish(self):
        self.thread.join(4)
        self.client.close()
        assert not self.thread.is_alive()


def exchange(body, *, timeout=2):
    return transport.PinnedSinglePostHTTPS(
        address_ipv4="1.1.1.1", hostname=HOST, token=TOKEN,
        request_sha256=hashlib.sha256(body).hexdigest(),
    ).exchange(body, timeout=timeout)


def test_good_reply_travels_the_whole_connection_once_with_only_amazon_headers(monkeypatch):
    snapshot, operation = capture(), uuid4()
    body = prepare_captured_one_shot(
        snapshot, context(snapshot), operation, CONFIG).body_json.encode()
    raw = encoded(message(snapshot, operation))
    server = CannedAmazon(monkeypatch, response_wire(raw))
    try:
        assert decode(snapshot, operation, exchange(body)).candidate.run_id == operation
    finally:
        server.finish()
    [(head, received)] = server.requests
    assert received == body
    assert head.startswith(b"POST /model/in.anthropic.claude-haiku-5-5/invoke HTTP/1.1\r\n")
    assert b"\r\nHost: " + HOST.encode() + b"\r\n" in head
    assert b"\r\nAuthorization: Bearer " + TOKEN.encode() + b"\r\n" in head
    assert b"snowflake" not in head.lower()


@pytest.mark.parametrize("fault", ["slow", "throttled", "denied", "invalid", "redirect",
                                   "unavailable", "truncated", "html"])
def test_slow_refused_or_broken_connection_fails_once_without_leaking_or_retrying(
    fault, monkeypatch,
):
    body = b'{"synthetic":true}'
    raw = encoded({"message": "PRIVATE provider detail"})
    status = {"throttled": 429, "denied": 403, "invalid": 400, "redirect": 307,
              "unavailable": 503}.get(fault, 200)
    wire = response_wire(raw, status=status)
    if fault == "truncated":
        wire = wire[:-5]
    elif fault == "html":
        wire = response_wire(b"<html>", headers=[("Content-Type", "text/html"),
                                                 ("Content-Length", "6")])
    server = CannedAmazon(monkeypatch, wire, delay=0.6 if fault == "slow" else 0)
    started = time.monotonic()
    try:
        with pytest.raises(ValueError, match=f"^{transport.ERROR}$") as caught:
            exchange(body, timeout=0.3 if fault == "slow" else 2)
        assert caught.value.__suppress_context__
        if fault == "slow":
            assert time.monotonic() - started < 0.55
    finally:
        server.finish()
    assert len(server.requests) == 1


def bedrock_material():
    snapshot, _, pin, _ = call_material()
    config = CONFIG
    request = prepare_captured_one_shot(snapshot, context(snapshot), pin.operation_id, config)
    now = datetime.now(UTC)
    pin = ReviewedCallPin.model_validate(pin.model_dump() | {
        "hostname": HOST, "request_sha256": request.request_digest,
        "config_sha256": request.config_digest, "max_tokens": config.tokens,
        "starts_at": now - timedelta(seconds=5), "ends_at": now + timedelta(minutes=5),
    })
    return snapshot, config, pin, request.body_json.encode()


class TestCustody:
    """The existing one-attempt safety record around the Amazon request format."""

    @pytest.fixture
    def single_call_material(self):
        return bedrock_material()

    def test_good_answer_is_recorded_with_usage_then_released_once(self, assembly):  # noqa: F811
        s = assembly
        s.state["raw"] = encoded(message(s.snapshot, s.pin.operation_id))
        original = s.make()
        original.dispatch(context(s.snapshot))
        assert s.journal.status().phase == "observed"
        assert s.journal.status().reported_usage.output_tokens == 1500
        final = original.take_candidate(context(s.snapshot))
        assert final.candidate.binding == s.snapshot.binding
        denied(lambda: original.take_candidate(context(s.snapshot)))
        denied(lambda: s.make().dispatch(context(s.snapshot)))
        assert len(s.state["calls"]) == 1

    @pytest.mark.parametrize("fault", ["refusal", "garbled", "no-reply"])
    def test_failure_keeps_the_record_and_never_retries(self, assembly, fault):  # noqa: F811
        s = assembly
        s.state["raw"] = b"<html>busy</html>" if fault == "garbled" else encoded(
            message(s.snapshot, s.pin.operation_id, stop_reason="refusal", content=[]))
        s.state["fault"] = "provider" if fault == "no-reply" else None
        original = s.make()
        if fault == "refusal":
            original.dispatch(context(s.snapshot))
        else:
            denied(lambda: original.dispatch(context(s.snapshot)))
        denied(lambda: original.take_candidate(context(s.snapshot)))
        denied(lambda: s.make().dispatch(context(s.snapshot)))
        assert s.journal.status().phase == ("observed" if fault == "refusal" else "issued")
        assert s.journal.status().uncertain_units == s.pin.reserved_units
        assert len(s.state["calls"]) == 1


def test_one_providers_request_can_never_be_sent_to_the_other(assembly):  # noqa: F811
    s = assembly  # Cortex-format request and host.
    assert profile_matches_host(BEDROCK_INDIA_PROFILE, HOST)
    assert not profile_matches_host(BEDROCK_INDIA_PROFILE, s.pin.hostname)
    assert not profile_matches_host(s.config.profile, HOST)
    # Move an otherwise coherent request to Amazon's address: custody refuses it.
    from ciq_api import agent_provider_peer, agent_single_call_peer
    moved = ReviewedCallPin.model_validate(s.pin.model_dump() | {"hostname": HOST})
    digest = hashlib.sha256(moved.canonical().encode()).hexdigest()
    denied(lambda: s.make(
        pin=moved, receipt=agent_single_call_peer.SingleCallReceiptClient(moved),
        provider=agent_provider_peer.ReviewedProviderPeerClient(digest)))
    assert not s.state["calls"]
