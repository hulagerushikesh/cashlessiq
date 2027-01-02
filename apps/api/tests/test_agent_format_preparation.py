"""Daily Amazon format preparation, tested with canned replies and dummy keys."""

import fcntl
import json
import os
import re
import stat
import tempfile
from pathlib import Path

import pytest

from ciq_api import agent_format_preparation as prep
from ciq_api import agent_https_transport as transport
from ciq_api.agent_one_shot import (
    BEDROCK_INDIA_MODEL,
    BEDROCK_INDIA_PROFILE,
    CapturedOneShotConfig,
    _provider_settings,
)

START = 1_800_000_000.0
HOUR = 3600


def reply(**changes):
    return json.dumps({
        "id": "m", "type": "message", "role": "assistant", "model": BEDROCK_INDIA_MODEL,
        "stop_reason": "end_turn", "content": [{"type": "text", "text": "{}"}],
        "usage": {"input_tokens": 1, "output_tokens": 1}, **changes}).encode()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("no real connection in tests")
    monkeypatch.setattr(transport, "HTTPSConnection", forbidden)


@pytest.fixture
def folder():
    # Not the shared temporary folder: on Linux anyone may write there, so it is refused.
    with tempfile.TemporaryDirectory(prefix=".format-", dir=Path(__file__).parent) as parent:
        path = Path(parent) / "state"
        path.mkdir(mode=0o700)
        yield path


class Amazon:
    def __init__(self, answer=None):
        self.answer, self.calls = answer or reply(), []

    def __call__(self, request):
        self.calls.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def attempt(folder, amazon, at):
    return prep.prepare_format(folder, amazon, clock=lambda: at)


def test_request_shares_every_claims_format_and_holds_no_claim():
    body = json.loads(prep.preparation_request().body_json)
    claim = _provider_settings(CapturedOneShotConfig(
        profile=BEDROCK_INDIA_PROFILE, model=BEDROCK_INDIA_MODEL, seconds=8, tokens=2048))[1]
    assert body.pop("messages") == [{"role": "user", "content": prep.PREPARATION_TEXT}]
    assert body.pop("max_tokens") == 256 and claim.pop("max_tokens") == 2048
    assert body == claim


def test_ready_only_after_success_and_only_for_a_day(folder):
    amazon = Amazon()
    assert not prep.format_ready(folder, START)
    assert attempt(folder, amazon, START) == "prepared" and len(amazon.calls) == 1
    assert prep.format_ready(folder, START) and prep.format_ready(folder, START + 23.9 * HOUR)
    # Written out, so a wrong setting in the program cannot also change the test.
    assert not prep.format_ready(folder, START + 24 * HOUR - 30)
    assert not prep.format_ready(folder, START - 1)  # A clock set back is doubtful.
    path = folder / prep.STATE_FILE
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_renewal_waits_until_the_old_format_has_surely_expired(folder):
    amazon = Amazon()
    attempt(folder, amazon, START)
    for later in (1, 12 * HOUR, 24 * HOUR, 24 * HOUR + prep.PREPARATION_SECONDS):
        assert attempt(folder, amazon, START + later) == "not_due"
    assert len(amazon.calls) == 1
    again = START + 24 * HOUR + 180
    assert attempt(folder, amazon, again) == "prepared" and len(amazon.calls) == 2
    assert prep.format_ready(folder, again + HOUR)


@pytest.mark.parametrize("answer", [
    ValueError("agent_https_unavailable"), TimeoutError(), b"garbled",
    reply(model="claude-haiku-4-5"), reply(stop_reason="refusal", content=[]),
])
def test_failure_is_not_ready_and_is_limited_to_three_calls_a_day(folder, answer):
    amazon = Amazon(answer)
    assert attempt(folder, amazon, START) == "failed"
    assert not prep.format_ready(folder, START + 1)
    assert attempt(folder, amazon, START + HOUR - 1) == "not_due"
    results = [attempt(folder, amazon, START + n * 600) for n in range(6, 144)]
    assert results.count("failed") == 2 and len(amazon.calls) == 3
    assert attempt(folder, amazon, START + 24 * HOUR) == "failed"


def test_recovery_after_a_failure(folder):
    attempt(folder, Amazon(ValueError()), START)
    assert attempt(folder, Amazon(), START + HOUR) == "prepared"
    assert prep.format_ready(folder, START + HOUR)


def test_a_crash_during_the_call_is_still_counted(folder):
    with pytest.raises(KeyboardInterrupt):
        attempt(folder, lambda _: (_ for _ in ()).throw(KeyboardInterrupt), START)
    amazon = Amazon()
    assert not prep.format_ready(folder, START + 1)
    assert attempt(folder, amazon, START + 60) == "not_due" and not amazon.calls


def test_two_runs_at_once_make_one_call(folder):
    held = os.open(folder, os.O_RDONLY)
    fcntl.flock(held, fcntl.LOCK_EX)
    amazon = Amazon()
    assert attempt(folder, amazon, START) == "busy" and not amazon.calls
    os.close(held)
    assert attempt(folder, amazon, START) == "prepared"


def test_a_changed_answer_format_needs_its_own_preparation(folder, monkeypatch):
    attempt(folder, Amazon(), START)
    monkeypatch.setattr(prep, "_format_digest", lambda: "0" * 64)
    assert not prep.format_ready(folder, START + 1)
    assert attempt(folder, Amazon(), START + HOUR) == "prepared"


@pytest.mark.parametrize("damage", [
    b"{", b"[]", b'{"format":"x","attempts":[1],"prepared_at":2}',
    b'{"format":"x","attempts":[1,2,3,4],"prepared_at":null}',
    b'{"format":"x","attempts":[2,1],"prepared_at":null}',
    b'{"format":"x","attempts":[true],"prepared_at":null}',
])
def test_a_damaged_record_makes_no_call(folder, damage):
    path = folder / prep.STATE_FILE
    path.write_bytes(damage)
    path.chmod(0o600)
    amazon = Amazon()
    with pytest.raises(ValueError, match=prep.ERROR):
        attempt(folder, amazon, START)
    assert not prep.format_ready(folder, START) and not amazon.calls
    assert path.read_bytes() == damage


def test_a_shared_folder_linked_record_or_clock_set_back_makes_no_call(folder):
    amazon = Amazon()
    folder.chmod(0o755)
    with pytest.raises(ValueError):
        attempt(folder, amazon, START)
    folder.chmod(0o700)
    (folder / prep.STATE_FILE).symlink_to(folder / "elsewhere")
    with pytest.raises(ValueError):
        attempt(folder, amazon, START)
    (folder / prep.STATE_FILE).unlink()
    attempt(folder, Amazon(ValueError()), START)
    with pytest.raises(ValueError):
        attempt(folder, amazon, START - 2 * HOUR)
    assert not amazon.calls


def test_a_folder_others_can_replace_makes_no_call(folder):
    amazon = Amazon()
    folder.parent.chmod(0o777)
    for path in (folder, Path("state"), folder / ".." / "state"):
        with pytest.raises(ValueError, match=prep.ERROR):
            attempt(path, amazon, START)
    assert not amazon.calls and not list(folder.iterdir())


def test_long_wait_is_for_this_one_request_only(monkeypatch):
    waited = []

    def connection(_self, *, context, timeout):
        waited.append(timeout)
        raise OSError

    monkeypatch.setattr(prep.FormatPreparationPost, "_connection", connection)
    with pytest.raises(ValueError):
        prep.FormatPreparationPost(token="DUMMY-key").send(prep.preparation_request())
    assert 119 < waited[0] <= 120
    with pytest.raises(ValueError):  # A claim's body is refused before any connection.
        prep.FormatPreparationPost(token="DUMMY-key").exchange(b"{}", timeout=120)
    assert len(waited) == 1 and transport.SinglePostHTTPS._max_seconds == 10


def test_nothing_in_the_product_switches_it_on():
    source = Path(prep.__file__).parent
    users = [path.name for path in source.glob("**/*.py")
             if re.search(r"(?:import|from|-m|['\"]).*agent_format_preparation", path.read_text())]
    assert users == []
