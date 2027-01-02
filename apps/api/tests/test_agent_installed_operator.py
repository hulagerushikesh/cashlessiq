"""The protected handoff fetches the Anthropic pass itself. Canned replies only."""

import hashlib
import io
import json
import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from single_call_fixtures import call_material

from ciq_api import agent_installed_operator as m
from ciq_api.agent_anthropic_pass import AnthropicAccess, AnthropicPass
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_https_transport import ANTHROPIC_HOST
from ciq_api.agent_installed_handoff import MAXIMUM, canonical

PASS = "sk-ant-oat01-DUMMY-canned-pass-only"
ACCESS = {
    "organization_id": "00000000-0000-4000-8000-000000000000",
    "federation_rule_id": "fdrl_DUMMY", "service_account_id": "svac_DUMMY",
    "workspace_id": "wrkspc_DUMMY",
    "google_email": "ciq-preview-runtime@cashlessiq-dev-rush.iam.gserviceaccount.com",
    "google_subject": "100000000000000000001", "instance_name": "ciq-private-test",
}


def document(access=ACCESS, **changes):
    now = datetime.now(UTC)
    pin = call_material()[2].model_copy(update={
        "hostname": ANTHROPIC_HOST, "starts_at": now - timedelta(minutes=1),
        "ends_at": now + timedelta(minutes=30),
        "provider_identity_sha256": m.access_sha256(AnthropicAccess(**ACCESS)), **changes})
    return {
        "pin_sha256": hashlib.sha256(pin.canonical().encode()).hexdigest(),
        "enrollment_sha256": "b" * 64, "credentials": {"DUMMY": "passwords"},
        "material": {"custody": {"login": "DUMMY", "pin": json.loads(pin.canonical())},
                     "anthropic_access": dict(access)},
    }


@pytest.fixture
def asked(monkeypatch):
    state = SimpleNamespace(calls=[], lasts=600)

    def fetch(access):
        state.calls.append(access)
        if state.lasts is None:
            raise ValueError("anthropic_pass_unavailable")
        return AnthropicPass(SecretStr(PASS), int(time.time()) + state.lasts)

    monkeypatch.setattr(m, "anthropic_pass", fetch)
    return state


def test_reviewed_identifiers_become_one_pass_and_nothing_else_changes(asked):
    given = document()
    before = canonical_json(given)
    answer = m.with_provider_token(given)
    assert asked.calls == [AnthropicAccess(**ACCESS)]
    assert answer["material"] == {
        "custody": given["material"]["custody"], "provider_token": PASS}
    assert {k: v for k, v in answer.items() if k != "material"} == {
        k: v for k, v in given.items() if k != "material"}
    assert canonical_json(given) == before


def test_the_longest_accepted_pass_still_fits_the_handoff(asked, monkeypatch):
    longest = "sk-ant-oat01-" + "x" * 4096
    monkeypatch.setattr(m, "anthropic_pass", lambda _access: AnthropicPass(
        SecretStr(longest), int(time.time()) + 600))
    material = m.with_provider_token(document())["material"]
    assert material["provider_token"] == longest and len(canonical(material)) < MAXIMUM // 2


def swap(given, **material):
    given["material"] = {"custody": given["material"]["custody"], **material}


@pytest.mark.parametrize("fault", [
    "pasted-key", "both", "neither", "other-pin", "changed-pin", "extra-pin", "expired",
    "early", "other-approval", "other-server", "bad-identifier", "extra-identifier",
    "missing-identifier", "extra-field", "missing-field", "not-an-object",
])
def test_anything_the_approval_does_not_name_is_refused_before_asking(asked, fault):
    given = document()
    if fault == "pasted-key":
        swap(given, provider_token="DUMMY-pasted-key")
    elif fault == "both":
        given["material"]["provider_token"] = "DUMMY-pasted-key"
    elif fault == "neither":
        swap(given)
    elif fault == "other-pin":
        given["pin_sha256"] = "0" * 64
    elif fault == "changed-pin":
        given["material"]["custody"]["pin"]["max_tokens"] += 1
    elif fault == "extra-pin":
        given["material"]["custody"]["pin"]["selector"] = "DUMMY"
    elif fault == "expired":
        given = document(ends_at=datetime.now(UTC) - timedelta(seconds=1))
    elif fault == "early":
        given = document(starts_at=datetime.now(UTC) + timedelta(minutes=1))
    elif fault == "other-approval":
        given = document(provider_identity_sha256="f" * 64)
    elif fault == "other-server":
        given = document({**ACCESS, "instance_name": "ciq-history-test"})
    elif fault == "bad-identifier":
        given = document({**ACCESS, "workspace_id": "default"})
    elif fault == "extra-identifier":
        given = document({**ACCESS, "address": "api.example.com"})
    elif fault == "missing-identifier":
        given["material"]["anthropic_access"].pop("workspace_id")
    elif fault == "extra-field":
        given["command"] = "DUMMY"
    elif fault == "missing-field":
        given.pop("credentials")
    else:
        given = [given]
    with pytest.raises((ValueError, TypeError)):
        m.with_provider_token(given)
    assert asked.calls == []


@pytest.mark.parametrize("lasts", [None, 60, 89])
def test_a_refused_or_nearly_finished_pass_is_not_asked_for_again(asked, lasts):
    asked.lasts = lasts
    with pytest.raises(ValueError):
        m.with_provider_token(document())
    assert len(asked.calls) == 1


def test_a_pass_outlives_both_bounded_units():
    seconds = int(m.POLICY["RuntimeMaxUSec"].removesuffix("s"))
    assert 2 * seconds < m.MINIMUM_PASS_SECONDS


@pytest.mark.parametrize("custody", [
    {}, {"pin": {"hostname": "reviewed-account.snowflakecomputing.com"}}])
def test_other_providers_are_unchanged_and_never_ask(asked, custody):
    given = {**document(), "material": {"custody": custody, "provider_token": "DUMMY"}}
    assert m.with_provider_token(given) is given
    given["material"] = {"custody": custody, "anthropic_access": dict(ACCESS)}
    with pytest.raises(ValueError):
        m.with_provider_token(given)
    assert asked.calls == []


@pytest.fixture
def program(monkeypatch):
    """Only the Linux surroundings are replaced; main's own order is real."""
    from pathlib import Path

    events = []
    monkeypatch.setattr(m.sys, "argv", ["source"])
    monkeypatch.setattr(m.sys, "platform", "linux")
    monkeypatch.setattr(m.sys, "flags", SimpleNamespace(isolated=1, dont_write_bytecode=1))
    monkeypatch.setattr(m.os, "getresuid", lambda: (0, 0, 0), raising=False)
    monkeypatch.setattr(m.os, "getresgid", lambda: (0, 0, 0), raising=False)
    monkeypatch.setattr(m, "membership", lambda: "/system.slice/DUMMY.service")
    monkeypatch.setattr(m, "bounded", lambda *_: events.append("bounded"))
    monkeypatch.setattr(m.resource, "getrlimit", lambda _: (0, 0))
    monkeypatch.setattr(Path, "read_text", lambda path, *a, **k: (
        "header\n" if path.name == "swaps" else "0\n"))
    monkeypatch.setattr(m.sys, "stdin", SimpleNamespace(
        buffer=io.BytesIO(canonical_json(document()).encode())))

    def fetch(_access):
        events.append("pass")
        return AnthropicPass(SecretStr(PASS), int(time.time()) + 600)

    monkeypatch.setattr(m, "anthropic_pass", fetch)
    monkeypatch.setattr(m, "serve", lambda doc: events.append(
        ("serve", doc["material"]["provider_token"])))
    return events


def test_the_pass_is_ready_before_the_handoff_opens(program):
    assert m.main() == 0
    assert program == ["bounded", "pass", ("serve", PASS)]


def test_a_refusal_ends_the_program_before_the_handoff_opens(program, monkeypatch, capfd):
    def refuse(_access):
        raise ValueError("anthropic_pass_unavailable")
    monkeypatch.setattr(m, "anthropic_pass", refuse)
    assert m.main() == 125
    assert program == ["bounded"] and capfd.readouterr() == ("", "")
