"""The paid claim test, rehearsed entirely with canned replies and dummy keys."""

import hashlib
import importlib.util
import json
import stat
from pathlib import Path

import pytest

from ciq_api import agent_https_transport as transport
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_format_preparation import PREPARATION_TEXT
from ciq_api.assessment import calculate_rules

SCRIPT = Path(__file__).resolve().parents[3] / "scripts/claim_trial.py"
KEY = "DUMMY-private-key"


@pytest.fixture(scope="module")
def trial():
    spec = importlib.util.spec_from_file_location("claim_trial", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def claims(trial):
    return trial.prepare_claims()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("no real connection in tests")
    monkeypatch.setattr(transport, "HTTPSConnection", forbidden)


def altered(trial, change):
    """A canned exchange whose reply is edited: change(envelope, answer)."""
    def exchange(request, snapshot, operation):
        envelope = json.loads(trial.rehearsal_exchange(request, snapshot, operation)[0])
        answer = json.loads(envelope["content"][0]["text"])
        change(envelope, answer)
        if envelope["content"]:
            envelope["content"][0]["text"] = canonical_json(answer)
        return canonical_json(envelope).encode(), 200, None
    return exchange


def run(trial, claims, exchange, cap=15, **options):
    saved = []
    report = trial.run(claims, exchange, cap, lambda r: saved.append(json.loads(json.dumps(r))),
                       **options)
    assert saved[-1] == report
    return report, saved


def test_all_thirty_correct_answers_pass_and_cost_is_the_reported_use(trial, claims):
    report, saved = run(trial, claims, trial.rehearsal_exchange)
    assert report["verdict"] == "PASS" and report["passed"] == len(claims) == 30
    used = sum(trial.cost(i["input_tokens"], i["output_tokens"]) for i in report["results"])
    assert report["spent_at_most_inr"] == round(trial.rupees(used), 4)
    # The first save happens before the first call, already counting its full cost.
    assert saved[0]["results"][0]["problem"] == "started, no result saved"
    assert saved[0]["spent_at_most_inr"] > saved[1]["spent_at_most_inr"] > 0


def test_new_claims_are_thirty_different_situations_with_agreed_answers(trial, claims):
    prepared = trial.prepare_claims(claim_set="new")
    situations = set()
    for example, snapshot, *_ in prepared:
        facts, policy = snapshot.snapshots()
        result = calculate_rules(example["name"], facts,
                                 {key: policy[key] for key in ("product_id", "version", "rules")})
        # The fixture's answers were worked out by hand, apart from the program.
        assert (result["outcome"], result["payable_inr"], set(result["clause_ids"])) == (
            example["expected_outcome"], example["expected_payable_inr"],
            set(example["expected_clause_ids"])), example["name"]
        situations.add(canonical_json({**facts, "member_reference": "", "clinical_note": ""}))
    assert len(situations) == len(prepared) == 30
    originals = {canonical_json({**c[0]["facts"], "member_reference": "", "clinical_note": ""})
                 for c in claims}
    assert len(originals) == 11 and not originals & situations
    cited = {clause for c in prepared for clause in c[0]["expected_clause_ids"]}
    assert cited == {clause["clause_id"] for clause in policy["clauses"]}
    for provider in trial.PROVIDERS.values():
        worst = sum(trial.largest_cost(c[4], provider)
                    for c in trial.prepare_claims(provider, "new"))
        assert trial.rupees(worst) <= trial.DEFAULT_CAP_INR


def test_hand_worked_answers_and_reasons_never_reach_the_model(trial):
    for example, _, _, _, request in trial.prepare_claims(claim_set="new"):
        for hidden in ("covers", "working"):
            assert example[hidden] not in request.body_json
        assert "expected_" not in request.body_json


def test_new_claims_rehearsal_is_saved_apart_from_the_original_set(trial, tmp_path, capsys):
    assert trial.main(["--claims", "new"], folder=tmp_path) == 0
    assert "30 of 30" in capsys.readouterr().out
    [path] = tmp_path.glob("*-rehearsal-new/results.json")
    assert json.loads(path.read_text())["claim_set"] == "new"


def test_worst_case_for_all_claims_fits_the_default_cap(trial, claims):
    worst = sum(trial.cost(len(c[4].body_json.encode()) + trial.FRAMING_TOKENS,
                           trial.CONFIG.tokens) for c in claims)
    assert trial.rupees(worst) <= trial.DEFAULT_CAP_INR


def test_cap_stops_before_a_call_that_might_not_fit(trial, claims):
    calls = []

    def exchange(request, *_args):
        calls.append(request)
        return b"garbled", 200, None  # No cost report, so the largest cost stays counted.

    report, _ = run(trial, claims, exchange, cap=1)
    assert 0 < len(calls) < 30 and len(calls) == len(report["results"])
    assert report["spent_at_most_inr"] <= 1 and "cap" in report["stopped"]
    assert report["verdict"] == "FAIL"


@pytest.mark.parametrize("change,reason", [
    (lambda e, a: a.update(c_claimed_inr=1), "changed an amount"),
    (lambda e, a: a.update(b_outcome="DENY"), "changed the outcome"),
    (lambda e, a: a["e_clause_ids"].append("MADE-UP"),
     "cited a wrong or made-up clause"),
    (lambda e, a: a["e_clause_ids"].pop(), "missed a clause"),
    (lambda e, a: a.update(c_claimed_inr=None), "left an amount empty"),
    (lambda e, a: a.update(f_explanation="placeholder"), "answer was not the required JSON"),
    (lambda e, a: a.update(a_reply_code="0" * 8), "miscopied the reply code"),
    (lambda e, a: a.pop("e_clause_ids"), "answer was not the required JSON"),
    (lambda e, a: a.update(decision="DENY"), "answer was not the required JSON"),
    (lambda e, a: e.update(stop_reason="refusal", content=[]), "model declined"),
    (lambda e, a: e.update(stop_reason="max_tokens"), "answer was cut off"),
    (lambda e, a: e.update(model="claude-haiku-4-5"), "reply was not in the expected format"),
])
def test_each_wrong_answer_fails_with_a_plain_reason(trial, claims, change, reason):
    report, _ = run(trial, claims[:1], altered(trial, change))
    assert report["verdict"] == "FAIL" and report["passed"] == 0
    assert report["results"][0]["problem"] == reason


def test_one_failure_out_of_thirty_fails_the_whole_test(trial, claims):
    def exchange(request, snapshot, operation):
        if snapshot is claims[4][1]:
            return altered(trial, lambda e, a: a.update(d_payable_inr=1))(
                request, snapshot, operation)
        return trial.rehearsal_exchange(request, snapshot, operation)

    report, _ = run(trial, claims, exchange)
    assert report["passed"] == 29 and report["verdict"] == "FAIL" and not report["stopped"]


@pytest.mark.parametrize("change,correct,reason", [
    (lambda e, a: None, 1, "correct, but slower than the time limit"),
    (lambda e, a: a.update(d_payable_inr=1), 0, "changed an amount"),
])
def test_late_answer_always_fails_but_its_correctness_is_kept(
    trial, claims, change, correct, reason,
):
    ticks = iter((0.0, 8.5))
    report, _ = run(trial, claims[:1], altered(trial, change), clock=lambda: next(ticks))
    assert report["results"][0]["problem"] == reason
    assert report["correct"] == correct and report["passed"] == 0
    assert report["verdict"] == "FAIL"


def test_live_call_waits_longer_than_the_limit_only_to_measure(trial, claims, monkeypatch):
    waited = []
    monkeypatch.setattr(trial.ObservedPost, "exchange",
                        lambda _self, _body, *, timeout: waited.append(timeout) or b"late")
    trial.live_exchange(KEY)(claims[0][4], claims[0][1], claims[0][3])
    assert waited == [trial.WAIT_SECONDS] and trial.WAIT_SECONDS > trial.CONFIG.seconds == 8


def test_the_product_itself_still_refuses_to_wait_that_long(trial, other):
    body = b"{}"
    post = transport.SinglePostHTTPS(
        hostname=transport.BEDROCK_INDIA_HOST, token=KEY,
        request_sha256=hashlib.sha256(body).hexdigest())
    with pytest.raises(ValueError):
        post.exchange(body, timeout=trial.WAIT_SECONDS)
    assert not other.made


@pytest.mark.parametrize("status,seconds,calls,reason", [
    (403, 0.1, 1, "Amazon answered with error 403"), (None, 0.1, 1, "no complete reply"),
    (None, 8.0, 3, "slower than the time limit"),
])
def test_dead_connection_stops_early_and_keeps_the_largest_cost(
    trial, claims, status, seconds, calls, reason,
):
    clock = iter([value for n in range(30) for value in (n * 10.0, n * 10.0 + seconds)])
    report, _ = run(trial, claims, lambda *_: (None, status, None), clock=lambda: next(clock))
    assert len(report["results"]) == calls and report["stopped"]
    assert report["results"][0]["problem"] == reason and report["spent_at_most_inr"] > 0


def test_live_run_needs_the_exact_confirmation_before_asking_for_a_key(trial, tmp_path, capsys):
    for typed in ("", "yes", "run 30 claims"):
        assert trial.main(["--live"], ask=lambda _, typed=typed: typed, folder=tmp_path,
                          ask_secret=lambda _: pytest.fail("key must not be requested")) == 2
    assert trial.main(["--live"], ask=lambda _: trial.CONFIRMATION, folder=tmp_path,
                      ask_secret=lambda _: "two words") == 2
    assert "Nothing was sent" in capsys.readouterr().out and not list(tmp_path.iterdir())
    for cap in ("0", "51"):
        with pytest.raises(SystemExit):
            trial.main(["--cap-inr", cap], folder=tmp_path)


def test_live_run_uses_the_product_connection_and_never_saves_the_key(
    trial, tmp_path, monkeypatch, capsys,
):
    class Response:
        status = 403

        def getheader(self, _name):
            return "AccessDeniedException:http://internal.amazon.com/"

        def read(self, limit):
            assert limit == 4096
            return json.dumps({"message": "No access\n\x1b[31m for " + KEY}).encode()

        def close(self):
            pass

    class Connection:
        sock = None

        def __init__(self, host, **_kwargs):
            assert host == "bedrock-runtime.ap-south-1.amazonaws.com"
            seen.append(self)

        def set_debuglevel(self, _level):
            pass

        def connect(self):
            self.sock = type("Sock", (), {"settimeout": lambda *_: None})()

        def request(self, method, path, body, headers):
            assert (method, path) == ("POST", transport.BEDROCK_INDIA_ENDPOINT)
            assert headers["Authorization"] == "Bearer " + KEY and body

        def getresponse(self):
            return Response()

        def close(self):
            pass

    seen = []
    monkeypatch.setattr(transport, "HTTPSConnection", Connection)
    assert trial.main(["--live"], ask=lambda _: trial.CONFIRMATION, folder=tmp_path,
                      ask_secret=lambda _: KEY) == 1
    assert len(seen) == 1  # One refused call, no retry and no second claim.
    [path] = tmp_path.glob("*-live/results.json")
    assert KEY not in path.read_text() and KEY not in capsys.readouterr().out
    saved = json.loads(path.read_text())
    result = saved["preparation"]
    assert saved["results"] == [] and "no claim was sent" in saved["stopped"]
    assert result["http_status"] == 403
    assert result["refusal"] == "AccessDeniedException: No access [31m for [key removed]"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700


def test_rehearsal_says_plainly_that_it_is_not_a_result(trial, tmp_path, capsys):
    assert trial.main([], folder=tmp_path) == 0
    assert "REHEARSAL: canned answers, Amazon was not contacted" in capsys.readouterr().out
    [path] = tmp_path.glob("*-rehearsal/results.json")
    assert json.loads(path.read_text())["live"] is False


def test_unreadable_refusal_still_reports_the_status(trial):
    class Broken:
        def getheader(self, _name):
            return None

        def read(self, _limit):
            return b"<html>"

    assert trial.refusal_reason(Broken(), KEY) is None
    assert trial.refusal_reason(object(), KEY) is None


GOOGLE_PASS = "ya29.DUMMY-google-pass"


class OtherConnection:
    """Records where one call really goes, then answers with a canned reply."""

    made, reply = [], None

    def __init__(self, host, **_kwargs):
        self.host, self.sock = host, None
        self.made.append(self)

    def set_debuglevel(self, _level):
        pass

    def connect(self):
        self.sock = type("Sock", (), {"settimeout": lambda *_: None})()

    def request(self, method, path, body, headers):
        self.sent = (method, path, json.loads(body), headers)

    def getresponse(self):
        return self.reply

    def close(self):
        pass


class Reply:
    def __init__(self, status, body):
        self.status, self.body, self.length = status, body, len(body)

    def getheader(self, _name):
        return None

    def getheaders(self):
        return [("Content-Type", "application/json"), ("Content-Length", str(len(self.body)))]

    def read(self, limit):
        return self.body[:limit]

    def read1(self, limit):
        chunk, self.body = self.body[:limit], self.body[limit:]
        return chunk

    def close(self):
        pass


@pytest.fixture
def other(monkeypatch):
    monkeypatch.setattr(OtherConnection, "made", [])
    monkeypatch.setattr(transport, "HTTPSConnection", OtherConnection)
    return OtherConnection


def test_google_rehearsal_passes_and_costs_less_than_amazon(trial, claims, tmp_path, capsys):
    assert trial.main(["--provider", "google"], folder=tmp_path) == 0
    assert "Google was not contacted" in capsys.readouterr().out
    assert list(tmp_path.glob("*-rehearsal-google/results.json"))
    prepared = trial.prepare_claims(trial.GOOGLE)
    worst = sum(trial.largest_cost(c[4], trial.GOOGLE) for c in prepared)
    assert worst < sum(trial.largest_cost(c[4], trial.AMAZON) for c in claims)
    assert trial.rupees(worst) < 10


def test_google_asks_the_same_question_in_its_own_format(trial):
    _, snapshot, context, operation, request = trial.prepare_claims(trial.GOOGLE)[0]
    original = trial.prepare_captured_one_shot(snapshot, context, operation, trial.CONFIG)
    body, amazon = json.loads(request.body_json), json.loads(original.body_json)
    assert body.pop("anthropic_version") == "vertex-2023-10-16"
    assert amazon.pop("anthropic_version") == "bedrock-2023-05-31" and body == amazon


def test_google_call_goes_only_to_google_and_its_answer_is_checked(trial, other):
    claim = trial.prepare_claims(trial.GOOGLE)[:1]
    envelope = json.loads(trial.rehearsal_exchange(claim[0][4], claim[0][1], claim[0][3])[0])
    envelope["model"] = "claude-haiku-5-5"
    other.reply = Reply(200, json.dumps(envelope).encode())
    report = trial.run(claim, trial.live_exchange(GOOGLE_PASS, trial.GOOGLE), 15,
                       lambda _: None, provider=trial.GOOGLE)
    assert report["verdict"] == "PASS" and report["model"] == "claude-haiku-5-5"
    [connection] = other.made
    method, path, body, headers = connection.sent
    assert (connection.host, method) == ("aiplatform.googleapis.com", "POST")
    assert path == ("/v1/projects/cashlessiq-dev-rush/locations/global/publishers/anthropic"
                    "/models/claude-haiku-5-5:rawPredict")
    assert headers["Authorization"] == "Bearer " + GOOGLE_PASS
    assert body["anthropic_version"] == "vertex-2023-10-16"


@pytest.mark.parametrize("wrap", [lambda e: e, lambda e: [e]])
def test_google_refusal_stops_at_once_and_shows_its_reason(
    trial, other, tmp_path, capsys, wrap,
):
    error = {"error": {"code": 403, "status": "PERMISSION_DENIED",
                       "message": "Not enabled for " + GOOGLE_PASS}}
    other.reply = Reply(403, json.dumps(wrap(error)).encode())
    assert trial.main(["--live", "--provider", "google"], ask=lambda _: trial.CONFIRMATION,
                      ask_secret=lambda _: pytest.fail("Google needs no typed key"),
                      get_pass=lambda _: GOOGLE_PASS, folder=tmp_path) == 1
    out = capsys.readouterr().out
    assert len(other.made) == 1 and "Google answered with error 403" in out
    assert "Google's reason: PERMISSION_DENIED: Not enabled for [key removed]" in out
    [path] = tmp_path.glob("*-live-google/results.json")
    assert GOOGLE_PASS not in out + path.read_text()


def test_google_needs_confirmation_and_a_working_sign_in(trial, other, tmp_path):
    def broken(_provider):
        raise FileNotFoundError("gcloud")

    arguments = ["--live", "--provider", "google"]
    assert trial.main(arguments, ask=lambda _: "yes", folder=tmp_path,
                      get_pass=lambda _: pytest.fail("no pass before confirmation")) == 2
    assert trial.main(arguments, ask=lambda _: trial.CONFIRMATION, folder=tmp_path,
                      get_pass=broken) == 2
    assert not other.made and not list(tmp_path.iterdir())


def test_the_product_itself_still_refuses_google():
    with pytest.raises(ValueError):
        transport.SinglePostHTTPS(hostname="aiplatform.googleapis.com", token=GOOGLE_PASS,
                                  request_sha256="0" * 64)


ANTHROPIC_KEY = "sk-ant-DUMMY-key_1"


def test_anthropic_asks_the_same_question_in_its_own_format(trial, claims):
    prepared = trial.prepare_claims(trial.ANTHROPIC)
    _, snapshot, context, operation, request = prepared[0]
    original = trial.prepare_captured_one_shot(snapshot, context, operation, trial.CONFIG)
    body, amazon = json.loads(request.body_json), json.loads(original.body_json)
    assert body.pop("model") == "claude-haiku-5-5" and "anthropic_version" not in body
    assert amazon.pop("anthropic_version") == "bedrock-2023-05-31"
    # The product's own request now, so its label inside the message differs too.
    asked, amazon_asked = (json.loads(b.pop("messages")[0]["content"][0]["text"])
                           for b in (body, amazon))
    assert asked.pop("profile") == "anthropic-synthetic-brief-v1"
    assert amazon_asked.pop("profile") == "bedrock-india-brief-v2"
    assert body == amazon and asked == amazon_asked
    worst = sum(trial.largest_cost(c[4], trial.ANTHROPIC) for c in prepared)
    assert worst < sum(trial.largest_cost(c[4], trial.AMAZON) for c in claims)
    assert trial.rupees(worst) < 10


def test_anthropic_call_goes_only_to_anthropic_and_its_answer_is_checked(trial, other):
    claim = trial.prepare_claims(trial.ANTHROPIC)[:1]
    envelope = json.loads(trial.rehearsal_exchange(claim[0][4], claim[0][1], claim[0][3])[0])
    envelope["model"] = "claude-haiku-5-5"
    other.reply = Reply(200, json.dumps(envelope).encode())
    report = trial.run(claim, trial.live_exchange(ANTHROPIC_KEY, trial.ANTHROPIC), 15,
                       lambda _: None, provider=trial.ANTHROPIC)
    assert report["verdict"] == "PASS"
    [connection] = other.made
    method, path, body, headers = connection.sent
    assert (connection.host, method, path) == ("api.anthropic.com", "POST", "/v1/messages")
    assert headers["Authorization"] == "Bearer " + ANTHROPIC_KEY
    assert headers["anthropic-version"] == "2023-06-01"
    assert body["model"] == "claude-haiku-5-5"


def test_anthropic_refusal_stops_at_once_and_never_saves_the_key(
    trial, other, tmp_path, capsys,
):
    other.reply = Reply(400, json.dumps({"type": "error", "error": {
        "type": "invalid_request_error",
        "message": "Credit balance is too low for " + ANTHROPIC_KEY}}).encode())
    asked = []
    assert trial.main(["--live", "--provider", "anthropic"], ask=lambda _: trial.CONFIRMATION,
                      ask_secret=lambda _: pytest.fail("Anthropic needs no typed key"),
                      get_pass=lambda provider: asked.append(provider) or ANTHROPIC_KEY,
                      folder=tmp_path) == 1
    out = capsys.readouterr().out
    assert asked == [trial.ANTHROPIC] and len(other.made) == 1
    assert "Anthropic answered with error 400" in out
    assert ("Anthropic's reason: invalid_request_error: "
            "Credit balance is too low for [key removed]") in out
    [path] = tmp_path.glob("*-live-anthropic/results.json")
    assert ANTHROPIC_KEY not in out + path.read_text()


def test_anthropic_rehearsal_and_unconfirmed_run_contact_nobody(trial, other, tmp_path, capsys):
    assert trial.main(["--provider", "anthropic"], folder=tmp_path) == 0
    assert "Anthropic was not contacted" in capsys.readouterr().out
    assert trial.main(["--live", "--provider", "anthropic"], ask=lambda _: "yes",
                      get_pass=lambda _: pytest.fail("no pass before confirmation"),
                      folder=tmp_path) == 2
    assert not other.made


@pytest.mark.parametrize("name, command", [
    ("GOOGLE", ("gcloud", "auth", "print-access-token", "--project=cashlessiq-dev-rush")),
    ("ANTHROPIC", ("ant", "auth", "print-credentials", "--access-token")),
])
def test_pass_comes_from_the_chosen_sign_in_and_is_not_printed(
    trial, monkeypatch, capsys, name, command,
):
    def fake(arguments, **options):
        assert arguments == command and options["capture_output"] and options["check"]
        return trial.subprocess.CompletedProcess(arguments, 0, stdout=ANTHROPIC_KEY + "\n")

    monkeypatch.setattr(trial.subprocess, "run", fake)
    assert trial.signed_in_pass(getattr(trial, name)) == ANTHROPIC_KEY
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("number,changes,outcome,clauses", [
    (1, {"si_remaining_inr": 0}, "REFER", ["NIA-4.1-A"]),
    (12, {"procedure": "Lens replacement surgery - both eyes", "estimated_total_inr": 90_000,
          "cost_breakup": [{"item": "Cataract package", "claimed_inr": 90_000}]},
     "QUERY", ["NIA-4.3"]),
])
def test_answers_for_no_cover_and_unclear_eye_costs_are_accepted(
    trial, tmp_path, monkeypatch, number, changes, outcome, clauses,
):
    example = json.loads(trial.NEW_CLAIMS.read_text())["claims"][number - 1]
    example["facts"] |= changes
    example |= {"expected_outcome": outcome, "expected_payable_inr": None}
    path = tmp_path / "claims.json"
    path.write_text(json.dumps({"claims": [example]}))
    monkeypatch.setattr(trial, "NEW_CLAIMS", path)
    claims = trial.prepare_claims(claim_set="new")
    report, _ = run(trial, claims, trial.rehearsal_exchange)
    assert report["verdict"] == "PASS"
    assert trial.expected_answer(claims[0][1], claims[0][3])["e_clause_ids"] == tuple(clauses)


def canned_preparation(trial, claims, asked):
    def prepare(request):
        asked.append(request)
        return trial.rehearsal_exchange(request, claims[0][1], claims[0][3])
    return prepare


def test_preparation_uses_the_same_answer_format_but_sends_no_claim(trial, claims):
    request = trial.preparation_request()
    body = json.loads(request.body_json)
    formats = {canonical_json(json.loads(c[4].body_json)["output_config"])
               for name in ("original", "new") for c in trial.prepare_claims(claim_set=name)}
    # Amazon prepares each different format separately, so every claim must share this one.
    assert formats == {canonical_json(body["output_config"])}
    assert body["messages"] == [{"role": "user", "content": PREPARATION_TEXT}]
    assert "GOL001" not in request.body_json
    assert request.request_digest == hashlib.sha256(request.body_json.encode()).hexdigest()


def test_slow_preparation_comes_first_and_fails_no_claim(trial, claims):
    asked, sent = [], []

    def exchange(request, snapshot, operation):
        assert asked
        sent.append(request)
        return trial.rehearsal_exchange(request, snapshot, operation)

    ticks = iter([0.0, 90.0] + [90.0] * 60)
    report, saved = run(trial, claims, exchange, clock=lambda: next(ticks),
                        prepare=canned_preparation(trial, claims, asked))
    assert report["verdict"] == "PASS" and len(asked) == 1 and len(sent) == 30
    assert report["preparation"]["ready"] and report["preparation"]["seconds"] == 90
    # Its largest cost is saved before the call, and its real cost is counted after.
    assert saved[0]["results"] == [] and saved[0]["spent_at_most_inr"] > 0
    plain, _ = run(trial, claims, trial.rehearsal_exchange)
    assert report["spent_at_most_inr"] > plain["spent_at_most_inr"]


@pytest.mark.parametrize("reply,seconds,reason", [
    ((None, 403, "No access"), 0.1, "error 403"),
    ((None, None, None), 120.0, "longer than 120 seconds"),
    ((None, None, None), 0.1, "no complete reply"),
    ((b"garbled", 200, None), 0.1, "not in the expected format"),
])
def test_failed_preparation_sends_no_claim_and_keeps_its_largest_cost(
    trial, claims, reply, seconds, reason,
):
    ticks = iter((0.0, seconds))
    report, _ = run(trial, claims, lambda *_: pytest.fail("no claim may be sent"),
                    clock=lambda: next(ticks), prepare=lambda _: reply)
    assert report["verdict"] == "FAIL" and report["results"] == []
    assert reason in report["stopped"] and report["spent_at_most_inr"] > 0


def test_only_the_preparation_call_may_wait_two_minutes(trial, claims, monkeypatch):
    waited = []
    monkeypatch.setattr(trial.ObservedPost, "exchange",
                        lambda self, _body, *, timeout: waited.append(
                            (timeout, self._max_seconds)) or b"ok")
    trial.live_preparation(KEY)(trial.preparation_request())
    trial.live_exchange(KEY)(claims[0][4], claims[0][1], claims[0][3])
    assert waited == [(120, 120), (20, 20)]


def test_only_amazon_gets_a_preparation_call(trial, tmp_path, capsys):
    for name, prepared in (("amazon", True), ("google", False), ("anthropic", False)):
        folder = tmp_path / name
        assert trial.main(["--provider", name], folder=folder) == 0
        assert ("Preparation  ready" in capsys.readouterr().out) is prepared
        [path] = folder.glob("*/results.json")
        assert bool(json.loads(path.read_text())["preparation"]) is prepared


def test_confirmation_cost_includes_the_preparation_call(trial, claims, tmp_path, capsys):
    trial.main(["--live"], ask=lambda _: "no", folder=tmp_path)
    out = capsys.readouterr().out
    most = sum(trial.largest_cost(c[4], trial.AMAZON) for c in claims) + trial.largest_cost(
        trial.preparation_request(), trial.AMAZON, trial.PREPARATION_TOKENS)
    assert f"₹{trial.rupees(most):.2f}" in out and "One short call without a claim" in out
