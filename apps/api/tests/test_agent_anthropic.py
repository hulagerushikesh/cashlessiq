"""Anthropic's own service, for made-up claims only, rehearsed with canned replies."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from single_call_fixtures import call_material
from test_agent_bedrock_india import CannedAmazon, encoded, message
from test_agent_contracts import POLICY, candidate, capture
from test_agent_contracts import context as unmarked
from test_agent_https_transport import response_wire
from test_agent_single_call_custody import (  # noqa: F401
    assembly,
    denied,
    single_call_material,
)

from ciq_api import agent_https_transport as transport
from ciq_api import agent_one_shot as one_shot
from ciq_api.agent_contracts import AgentContractError
from ciq_api.agent_one_shot import (
    ANTHROPIC_PROFILE,
    BEDROCK_INDIA_PROFILE,
    CORTEX_PROFILE,
    CapturedOneShotConfig,
    prepare_captured_one_shot,
    profile_matches_host,
)
from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_response import decode_single_call_final

HOST = "api.anthropic.com"
MODEL = "claude-haiku-5-5"
TOKEN = "DUMMY-only-pass"
CONFIG = CapturedOneShotConfig(profile=ANTHROPIC_PROFILE, model=MODEL, seconds=8, tokens=2048)
REFUSED = r"^captured_one_shot_unavailable$"


def made_up(snapshot, **changes):
    return unmarked(snapshot, synthetic_data=True, **changes)


def decode(snapshot, current, operation, raw):
    return decode_single_call_final(snapshot, current, operation, raw, profile=ANTHROPIC_PROFILE)


@pytest.mark.parametrize("index", range(len(POLICY["examples"])))
def test_every_made_up_claim_asks_what_amazon_is_asked_and_gets_the_same_checks(index):
    snapshot, operation = capture(index), uuid4()
    request = prepare_captured_one_shot(snapshot, made_up(snapshot), operation, CONFIG)
    amazon_config = CapturedOneShotConfig(
        profile=BEDROCK_INDIA_PROFILE, model="in.anthropic.claude-haiku-5-5",
        seconds=8, tokens=2048)
    amazon = prepare_captured_one_shot(snapshot, unmarked(snapshot), operation, amazon_config)
    ours, theirs = json.loads(request.body_json), json.loads(amazon.body_json)
    assert ours.pop("model") == MODEL and "anthropic_version" not in ours
    assert theirs.pop("anthropic_version")
    asked, amazon_asked = (json.loads(body.pop("messages")[0]["content"][0]["text"])
                           for body in (ours, theirs))
    assert asked.pop("profile") == ANTHROPIC_PROFILE and amazon_asked.pop("profile")
    assert ours == theirs and asked == amazon_asked
    assert request.config_digest != amazon.config_digest
    raw = encoded(message(snapshot, operation))
    final = decode(snapshot, made_up(snapshot), operation, raw)
    assert final.candidate.model_dump(mode="json") == candidate(snapshot, operation)
    for wrong in ({"stop_reason": "refusal"}, {"model": "claude-haiku-4-5"}):
        with pytest.raises(AgentContractError):
            decode(snapshot, made_up(snapshot), operation,
                   encoded(message(snapshot, operation, **wrong)))


def test_a_claim_not_marked_made_up_is_refused_before_a_request_exists():
    snapshot, operation = capture(), uuid4()
    marked = made_up(snapshot)
    assert unmarked(snapshot).synthetic_data is False  # Forgetting the mark refuses.
    for current in (unmarked(snapshot), marked.model_copy(update={"synthetic_data": "true"}),
                    marked.model_copy(update={"synthetic_data": 1}),
                    marked.model_copy(update={"synthetic_data": None})):
        with pytest.raises(AgentContractError, match=REFUSED):
            prepare_captured_one_shot(snapshot, current, operation, CONFIG)
    with pytest.raises(AgentContractError):
        decode(snapshot, unmarked(snapshot), operation, encoded(message(snapshot, operation)))


def test_only_the_reviewed_model_and_exact_address_are_accepted():
    snapshot = capture()
    for model in ("claude-haiku-4-5", "claude-opus-5-6", "in.anthropic.claude-haiku-5-5", "auto"):
        with pytest.raises(AgentContractError, match=REFUSED):
            prepare_captured_one_shot(snapshot, made_up(snapshot), uuid4(),
                                      CONFIG.model_copy(update={"model": model}))
    transport.SinglePostHTTPS(hostname=HOST, token=TOKEN, request_sha256="a" * 64)
    for host in ("x." + HOST, HOST + ".attacker.com", HOST + ".", HOST.upper(), "anthropic.com"):
        with pytest.raises(ValueError, match=f"^{transport.ERROR}$"):
            transport.SinglePostHTTPS(hostname=host, token=TOKEN, request_sha256="a" * 64)


def test_no_providers_request_matches_another_providers_address():
    hosts = {CORTEX_PROFILE: "reviewed-account.snowflakecomputing.com",
             BEDROCK_INDIA_PROFILE: "bedrock-runtime.ap-south-1.amazonaws.com",
             ANTHROPIC_PROFILE: HOST}
    for profile, own in hosts.items():
        assert [host for host in hosts.values() if profile_matches_host(profile, host)] == [own]


def test_good_reply_travels_the_whole_connection_once_with_only_anthropic_headers(monkeypatch):
    snapshot, operation = capture(), uuid4()
    body = prepare_captured_one_shot(
        snapshot, made_up(snapshot), operation, CONFIG).body_json.encode()
    server = CannedAmazon(
        monkeypatch, response_wire(encoded(message(snapshot, operation))), host=HOST)
    try:
        raw = transport.PinnedSinglePostHTTPS(
            address_ipv4="1.1.1.1", hostname=HOST, token=TOKEN,
            request_sha256=hashlib.sha256(body).hexdigest(),
        ).exchange(body, timeout=2)
    finally:
        server.finish()
    assert decode(snapshot, made_up(snapshot), operation, raw).candidate.run_id == operation
    [(head, received)] = server.requests
    assert received == body and head.startswith(b"POST /v1/messages HTTP/1.1\r\n")
    for line in (b"Host: api.anthropic.com", b"anthropic-version: 2023-06-01",
                 b"Authorization: Bearer " + TOKEN.encode()):
        assert b"\r\n" + line + b"\r\n" in head + b"\r\n"
    assert b"snowflake" not in head.lower()


class TestCustody:
    """The existing one-attempt safety record around the Anthropic request."""

    @pytest.fixture
    def single_call_material(self, monkeypatch):
        snapshot, _, pin, _ = call_material()
        request = prepare_captured_one_shot(
            snapshot, made_up(snapshot), pin.operation_id, CONFIG)
        now = datetime.now(UTC)
        pin = ReviewedCallPin.model_validate(pin.model_dump() | {
            "hostname": HOST, "request_sha256": request.request_digest,
            "config_sha256": request.config_digest, "max_tokens": CONFIG.tokens,
            "starts_at": now - timedelta(seconds=5), "ends_at": now + timedelta(minutes=5),
        })
        return snapshot, CONFIG, pin, request.body_json.encode()

    def test_good_answer_is_released_once(self, assembly):  # noqa: F811
        s = assembly
        s.state["raw"] = encoded(message(s.snapshot, s.pin.operation_id))
        original = s.make(current=made_up(s.snapshot))
        original.dispatch(made_up(s.snapshot))
        assert original.take_candidate(made_up(s.snapshot)).candidate.binding == s.snapshot.binding
        denied(lambda: original.take_candidate(made_up(s.snapshot)))
        assert len(s.state["calls"]) == 1

    def test_unmarked_claim_is_refused_at_every_step_and_never_sent(self, assembly):  # noqa: F811
        s = assembly
        s.state["raw"] = encoded(message(s.snapshot, s.pin.operation_id))
        denied(lambda: s.make(current=unmarked(s.snapshot)))
        # Losing the mark after preparation stops it before the attempt is even issued.
        original = s.make(current=made_up(s.snapshot))
        denied(lambda: original.dispatch(unmarked(s.snapshot)))
        assert not s.state["calls"] and s.journal.status().phase != "issued"


def test_nothing_in_the_product_switches_it_on_or_marks_a_claim_made_up():
    source = Path(one_shot.__file__).parent
    selects = {path.name for path in source.glob("**/*.py")
               if "ANTHROPIC_PROFILE" in path.read_text() or ANTHROPIC_PROFILE in path.read_text()}
    assert selects == {"agent_one_shot.py"}
    assert not [path.name for path in source.glob("agent_*.py")
                if "synthetic_data=True" in path.read_text()]
