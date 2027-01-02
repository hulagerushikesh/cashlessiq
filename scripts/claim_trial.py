"""Send the 30 made-up golden claims to Claude Haiku 5.5, once each.

    apps/api/.venv/bin/python scripts/claim_trial.py            # rehearse, free
    apps/api/.venv/bin/python scripts/claim_trial.py --live     # PAID, owner only
    (add --provider anthropic or --provider google to use them, not Amazon in India)

Anthropic and Google are for these made-up claims only: they may process them in any
country. They live in this file and not in the product, which cannot select them.

The rehearsal contacts nobody. The live run asks for a typed confirmation and
then for the Amazon key, which is hidden, kept in memory and never saved. Google and
Anthropic use the temporary pass of the account signed in on this computer (gcloud or
ant) the same way. Every
claim goes through the product's own request, connection and answer checks.

The cap is conservative: before each call the largest possible cost of that call
is set aside, and the run stops if it does not fit. A call without a usable
report keeps its whole set-aside amount. Prices exclude tax.
"""

import argparse
import getpass
import json
import os
import subprocess
import sys
import time
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from ciq_api.agent_bedrock_response import parse_bedrock_message
from ciq_api.agent_brief_answer import reply_code
from ciq_api.agent_contracts import AgentContext, canonical_json, capture_input, fingerprint
from ciq_api.agent_https_transport import (
    BEDROCK_INDIA_HOST,
    BEDROCK_INDIA_MODEL,
    SinglePostHTTPS,
)
from ciq_api.agent_one_shot import (
    BEDROCK_INDIA_PROFILE,
    CapturedOneShotConfig,
    prepare_captured_one_shot,
)
from ciq_api.agent_single_call_response import (
    decode_single_call_final,
    inspect_single_call_response,
)
from ciq_api.assessment import calculate_rules

ROOT = Path(__file__).resolve().parents[1]
CONFIRMATION = "RUN 30 CLAIMS"
# The original set repeats 11 situations; the new set has 30 different ones.
NEW_CLAIMS = ROOT / "tests/fixtures/claim-trial/new-claims.json"


@dataclass(frozen=True)
class Provider:
    label: str
    model: str
    # Billionths of a dollar per token: 110 is $0.11 per million. Check both again
    # before a live run.
    input_nano_usd: int
    output_nano_usd: int
    # A fixed address outside the product's reviewed ones; None is the product's own.
    host: str | None = None
    path: str | None = None
    headers: tuple[tuple[str, str], ...] = ()
    # Prints a temporary pass for the signed-in account; empty asks for a typed key.
    pass_command: tuple[str, ...] = ()
    sign_in: str = ""


# Amazon's Mumbai price list, read 2 January 2027.
AMAZON = Provider("Amazon in India", BEDROCK_INDIA_MODEL, 110, 550)
GOOGLE_PROJECT = "cashlessiq-dev-rush"
# Google's partner model price page, global connection, read 2 January 2027.
GOOGLE = Provider(
    "Google Cloud, processed in any country", "claude-haiku-5-5", 100, 500,
    host="aiplatform.googleapis.com",
    path=(f"/v1/projects/{GOOGLE_PROJECT}/locations/global/publishers/anthropic"
          "/models/claude-haiku-5-5:rawPredict"),
    pass_command=("gcloud", "auth", "print-access-token", f"--project={GOOGLE_PROJECT}"),
    sign_in="gcloud auth login",
)
# Anthropic's price page, prompts up to 100,000 tokens, read 2 January 2027.
ANTHROPIC = Provider(
    "Anthropic's own service, processed in any country", "claude-haiku-5-5", 100, 500,
    host="api.anthropic.com", path="/v1/messages",
    headers=(("anthropic-version", "2023-06-01"),),
    pass_command=("ant", "auth", "print-credentials", "--access-token"),
    sign_in="ant auth login",
)
PROVIDERS = {"amazon": AMAZON, "google": GOOGLE, "anthropic": ANTHROPIC}
# The first word of a label can carry an apostrophe, so names are spelled out.
NAMES = {AMAZON: "Amazon", GOOGLE: "Google", ANTHROPIC: "Anthropic"}
INR_PER_USD = 100  # Deliberately rounded up.
DEFAULT_CAP_INR, MAX_CAP_INR = 15, 50
# A token covers at least one byte of text; the margin covers message framing.
FRAMING_TOKENS = 1_000
MAX_CONSECUTIVE_SILENT = 3
CONFIG = CapturedOneShotConfig(
    profile=BEDROCK_INDIA_PROFILE, model=BEDROCK_INDIA_MODEL, seconds=8, tokens=2048,
)
# A claim still fails after CONFIG.seconds. Waiting longer only shows how late the
# answer was and whether it was correct, instead of paying for a reply and losing it.
WAIT_SECONDS = 20
# Amazon prepares a new answer format on first use, which it says can take about 90
# seconds, and keeps it for 24 hours. Its guide advises waiting at least 120 seconds.
# One short call without a claim does this first, so no claim is failed for it.
PREPARATION_SECONDS = 120
PREPARATION_TOKENS = 256
PREPARATION_TEXT = (
    "This is a connection check with no claim. Use QUERY, null amounts, an empty clause "
    "list, the code 00000000 and the explanation: Connection check only, no claim was sent."
)


def cost(input_tokens, output_tokens, provider=AMAZON):
    return input_tokens * provider.input_nano_usd + output_tokens * provider.output_nano_usd


def largest_cost(request, provider, tokens=CONFIG.tokens):
    return cost(len(request.body_json.encode()) + FRAMING_TOKENS, tokens, provider)


def rupees(nano_usd):
    return nano_usd * INR_PER_USD / 1_000_000_000


def prepare_claims(provider=AMAZON, claim_set="original"):
    policy = json.loads(files("ciq_api").joinpath("fixtures/policy-template.json").read_text())
    examples = (policy["examples"] if claim_set == "original"
                else json.loads(NEW_CLAIMS.read_text())["claims"])
    claims = []
    for example in examples:
        snapshot = capture_input(
            tenant_id=uuid4(), request_id="REQ-" + example["name"], policy_id=uuid4(),
            input_revision=1, review_version=1, correlation_id=uuid4(),
            facts=deepcopy(example["facts"]), policy=deepcopy(policy),
        )
        context = AgentContext(
            binding=snapshot.binding, tenant_active=True, policy_approved=True,
            clinical_authorized=True, review_open=True,
        )
        operation = uuid4()
        request = prepare_captured_one_shot(snapshot, context, operation, CONFIG)
        if provider is not AMAZON:
            # The same question; only where the format and model are named differs.
            body = json.loads(request.body_json)
            del body["anthropic_version"]
            body |= ({"anthropic_version": "vertex-2023-10-16"} if provider is GOOGLE
                     else {"model": provider.model})
            request = request.model_copy(update={
                "body_json": canonical_json(body), "request_digest": fingerprint(body)})
        claims.append((example, snapshot, context, operation, request))
    return claims


def preparation_request(claims):
    """The same model, settings and answer format as every claim, without a claim."""
    request = claims[0][4]
    body = json.loads(request.body_json)
    body |= {"max_tokens": PREPARATION_TOKENS,
             "messages": [{"role": "user", "content": PREPARATION_TEXT}]}
    return request.model_copy(update={
        "body_json": canonical_json(body), "request_digest": fingerprint(body)})


def expected_answer(snapshot, operation):
    """The one correct set of figures and citations, from the deterministic rules."""
    facts, policy = snapshot.snapshots()
    result = calculate_rules(snapshot.binding.request_id, facts,
                             {key: policy[key] for key in ("product_id", "version", "rules")})
    return {
        "a_reply_code": reply_code(snapshot.binding, operation),
        "b_outcome": result["outcome"], "c_claimed_inr": result["claimed_inr"],
        "d_payable_inr": result["payable_inr"], "e_clause_ids": result["clause_ids"],
        "f_explanation": "Rehearsal only; no AI wrote this.",
    }


def problem(raw, expected):
    """Plain reason an answer failed. For reading only; the product check decides."""
    try:
        message = parse_bedrock_message(raw)
    except ValueError:
        return "reply was not in the expected format"
    if message.stop_reason != "end_turn":
        return {"refusal": "model declined", "max_tokens": "answer was cut off"}.get(
            message.stop_reason, "model stopped early")
    texts = message.final_texts()
    try:
        answer = json.loads(texts[0]) if texts and len(texts) == 1 else None
        if type(answer) is not dict:
            return "answer was not one JSON object"
        amounts = ("c_claimed_inr", "d_payable_inr")
        if any(answer[key] is None and expected[key] is not None for key in amounts):
            return "left an amount empty"
        if any(answer[key] != expected[key] for key in amounts):
            return "changed an amount"
        if answer["b_outcome"] != expected["b_outcome"]:
            return "changed the outcome"
        cited, wanted = set(answer["e_clause_ids"]), set(expected["e_clause_ids"])
        if cited - wanted:
            return "cited a wrong or made-up clause"
        if wanted - cited:
            return "missed a clause"
        if answer["a_reply_code"] != expected["a_reply_code"]:
            return "miscopied the reply code"
        return "answer was not the required JSON"
    except (ValueError, TypeError, KeyError):
        return "answer was not the required JSON"


def refusal_reason(response, token):
    """The provider's own short reason for refusing a call, made safe to print and save.

    The product drops these on purpose. This tool sends made-up claims only, and a
    refusal cannot be fixed without its reason.
    """
    try:
        kind = (response.getheader("x-amzn-errortype") or "").split(":")[0]
        try:
            message = json.loads(response.read(4096))
            message = message[0] if type(message) is list else message
            if "error" in message:  # Google's and Anthropic's shape
                message = message["error"]
                kind = kind or message.get("status") or message.get("type") or ""
            message = message.get("message") or message.get("Message") or ""
        except (ValueError, AttributeError, LookupError, TypeError):
            message = ""
        text = " ".join(f"{kind}: {message}".split())
        text = "".join(c for c in text if c.isprintable())
        return text.replace(token, "[key removed]")[:500].strip(": ") or None
    except Exception:
        return None  # The status number is still reported.


class ObservedPost(SinglePostHTTPS):
    """The product's connection, also noting the status and refusal reason."""

    status = reason = None
    _max_seconds = WAIT_SECONDS  # This program only; the product's own limit is shorter.

    def __init__(self, *, token, **pin):
        super().__init__(token=token, **pin)
        self._secret = token  # Memory only, so it can be removed from a reason.

    def _connection(self, *, context, timeout):
        connection = super()._connection(context=context, timeout=timeout)
        original, token = connection.getresponse, self._secret

        def getresponse():
            response = original()
            self.status = response.status
            if response.status != 200:
                self.reason = refusal_reason(response, token)
            return response

        connection.getresponse = getresponse
        return connection


class PreparationPost(ObservedPost):
    """The one call allowed to wait for Amazon to prepare the answer format."""

    _max_seconds = PREPARATION_SECONDS


class OtherPost(ObservedPost):
    """The same single-call connection, pointed at one provider's fixed address.

    The product's connection accepts only its reviewed hosts, and stays that way. So
    the parent checks the call as an Amazon one, and this class replaces the address
    and path before anything is sent. Nothing, including the key, reaches Amazon.
    """

    def __init__(self, *, provider, **pin):
        super().__init__(**pin)
        self._provider = provider

    def _connection(self, *, context, timeout):
        provider = self._provider
        self._host = provider.host
        connection = super()._connection(context=context, timeout=timeout)
        original = connection.request

        def request(method, _path, *, body, headers):
            return original(method, provider.path, body=body,
                            headers={**headers, **dict(provider.headers)})

        connection.request = request
        return connection


def signed_in_pass(provider):
    """A temporary pass for the signed-in account; kept in memory, never printed."""
    return subprocess.run(
        provider.pass_command, check=True, capture_output=True, text=True, timeout=60,
    ).stdout.strip()


def live_exchange(token, provider=AMAZON):
    def exchange(request, _snapshot, _operation):
        pin = {"hostname": BEDROCK_INDIA_HOST, "token": token,
               "request_sha256": request.request_digest}
        post = OtherPost(provider=provider, **pin) if provider.host else ObservedPost(**pin)
        try:
            raw = post.exchange(request.body_json.encode(), timeout=WAIT_SECONDS)
            return raw, post.status, None
        except ValueError:
            return None, post.status, post.reason
    return exchange


def live_preparation(token):
    def prepare(request):
        post = PreparationPost(hostname=BEDROCK_INDIA_HOST, token=token,
                               request_sha256=request.request_digest)
        try:
            raw = post.exchange(request.body_json.encode(), timeout=PREPARATION_SECONDS)
            return raw, post.status, None
        except ValueError:
            return None, post.status, post.reason
    return prepare


def rehearsal_exchange(request, snapshot, operation):
    """A correct canned reply. It says nothing about how a real model behaves."""
    text = canonical_json(expected_answer(snapshot, operation))
    return canonical_json({
        "id": "rehearsal", "type": "message", "role": "assistant", "model": BEDROCK_INDIA_MODEL,
        "stop_reason": "end_turn", "content": [{"type": "text", "text": text}],
        "usage": {"input_tokens": len(request.body_json) // 3, "output_tokens": len(text) // 2},
    }).encode(), 200, None


def run(claims, exchange, cap_inr, save, clock=time.monotonic, provider=AMAZON, prepare=None):
    """One call per claim, never a retry. Returns the report, saved after every step.

    With prepare, one call without a claim comes first. If it fails, no claim is sent.
    """
    cap = cap_inr * 1_000_000_000 // INR_PER_USD
    report = {"provider": provider.label, "model": provider.model, "cap_inr": cap_inr,
              "limit_seconds": CONFIG.seconds, "wait_seconds": WAIT_SECONDS,
              "stopped": None, "preparation": None, "results": []}
    spent = silent = 0
    company = NAMES[provider]

    def record():
        results = report["results"]
        report["passed"] = sum(item["passed"] for item in results)
        report["correct"] = sum(item["correct"] for item in results)
        report["verdict"] = "PASS" if (
            report["passed"] == len(claims) and not report["stopped"]) else "FAIL"
        report["spent_at_most_inr"] = round(rupees(spent), 4)
        save(report)

    if prepare:
        request = preparation_request(claims)
        reserve = largest_cost(request, provider, PREPARATION_TOKENS)
        if spent + reserve > cap:
            report["stopped"] = "the preparation call might not fit under the spending cap"
            record()
            return report
        spent += reserve
        item = report["preparation"] = {
            "ready": False, "seconds": None, "http_status": None, "refusal": None, "reply": None}
        record()
        started = clock()
        raw, item["http_status"], item["refusal"] = prepare(request)
        item["seconds"] = round(clock() - started, 2)
        if raw is not None:
            item["reply"] = raw.decode("utf-8", "replace")
            try:
                usage = inspect_single_call_response(
                    raw, profile=BEDROCK_INDIA_PROFILE).reported_usage
                spent += cost(usage.input_tokens, usage.output_tokens, provider) - reserve
                item["ready"] = True
            except ValueError:
                pass  # Not a reply from the expected model, so do not send claims.
        if not item["ready"]:
            if item["http_status"] not in (None, 200):
                why = f"{company} answered with error {item['http_status']}"
            elif raw is not None:
                why = "its reply was not in the expected format"
            elif item["seconds"] >= PREPARATION_SECONDS * 0.95:
                why = f"{company} took longer than {PREPARATION_SECONDS} seconds"
            else:
                why = "there was no complete reply"
            report["stopped"] = f"the preparation call failed because {why}; no claim was sent"
            record()
            return report
        record()

    for example, snapshot, context, operation, request in claims:
        reserve = largest_cost(request, provider)
        if spent + reserve > cap:
            report["stopped"] = "the next claim might not fit under the spending cap"
            break
        # Count and save the largest cost first: a crash must not hide a call.
        spent += reserve
        item = {"claim": example["name"], "passed": False, "correct": False,
                "problem": "started, no result saved", "seconds": None, "http_status": None,
                "refusal": None, "input_tokens": None, "output_tokens": None, "reply": None}
        report["results"].append(item)
        record()
        started = clock()
        raw, item["http_status"], item["refusal"] = exchange(request, snapshot, operation)
        item["seconds"] = round(clock() - started, 2)
        if raw is None:
            silent += 1
            slow = item["seconds"] >= CONFIG.seconds * 0.95
            if item["http_status"] not in (None, 200):
                item["problem"] = f"{company} answered with error {item['http_status']}"
            else:
                item["problem"] = "slower than the time limit" if slow else "no complete reply"
            if len(report["results"]) == 1 and not slow:
                report["stopped"] = "the first call failed; fix the cause before another run"
            elif silent == MAX_CONSECUTIVE_SILENT:
                report["stopped"] = f"{silent} calls in a row gave no usable reply"
        else:
            silent = 0
            item["reply"] = raw.decode("utf-8", "replace")
            try:
                usage = inspect_single_call_response(
                    raw, profile=BEDROCK_INDIA_PROFILE).reported_usage
                item["input_tokens"] = usage.input_tokens
                item["output_tokens"] = usage.output_tokens
                spent += cost(usage.input_tokens, usage.output_tokens, provider) - reserve
            except ValueError:
                pass  # No trusted count, so the whole set-aside amount stays spent.
            try:
                final = decode_single_call_final(snapshot, context, operation, raw,
                                                 profile=BEDROCK_INDIA_PROFILE).candidate
                item["correct"] = (
                    final.outcome == example["expected_outcome"]
                    and final.payable_inr == example["expected_payable_inr"])
                item["passed"] = item["correct"] and item["seconds"] <= CONFIG.seconds
                if not item["correct"]:
                    item["problem"] = "differs from the signed-off result"
                else:
                    item["problem"] = None if item["passed"] else (
                        "correct, but slower than the time limit")
            except ValueError:
                item["problem"] = problem(raw, expected_answer(snapshot, operation))
        record()
        if report["stopped"]:
            break
    record()
    return report


def results_file(folder, live, provider=AMAZON, claim_set="original"):
    """Create a new private folder; never reuse or replace an earlier result."""
    name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + ("-live" if live else "-rehearsal")
    name += "" if provider is AMAZON else "-" + NAMES[provider].lower()
    name += "" if claim_set == "original" else "-" + claim_set
    target = folder / name
    folder.mkdir(parents=True, exist_ok=True)
    target.mkdir(mode=0o700)
    path = target / "results.json"

    def save(report):
        temporary = target / "results.tmp"
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
            json.dump({"live": live, "claim_set": claim_set, **report}, out, indent=1)
        temporary.replace(path)

    return path, save


def main(argv=None, *, ask=input, ask_secret=getpass.getpass, get_pass=signed_in_pass,
         folder=ROOT / "output/claim-trial"):
    parser = argparse.ArgumentParser(description="Test 30 made-up claims, one call each.")
    parser.add_argument("--live", action="store_true", help="PAID: call the provider")
    parser.add_argument("--provider", choices=PROVIDERS, default="amazon")
    parser.add_argument("--claims", choices=("original", "new"), default="original")
    parser.add_argument("--cap-inr", type=int, default=DEFAULT_CAP_INR)
    options = parser.parse_args(argv)
    if not 1 <= options.cap_inr <= MAX_CAP_INR:
        parser.error(f"the cap must be 1 to {MAX_CAP_INR} rupees")
    provider = PROVIDERS[options.provider]
    company = NAMES[provider]
    claims = prepare_claims(provider, options.claims)
    exchange, prepare = rehearsal_exchange, None
    if provider is AMAZON:
        def prepare(request):
            return rehearsal_exchange(request, claims[0][1], claims[0][3])
    if options.live:
        most = sum(largest_cost(claim[4], provider) for claim in claims)
        if prepare:
            most += largest_cost(preparation_request(claims), provider, PREPARATION_TOKENS)
        print(f"PAID RUN: {len(claims)} made-up claims ({options.claims} set) to {provider.model}.")
        print(f"Provider: {provider.label}.")
        if prepare:
            print("One short call without a claim comes first, to get the answer format ready. "
                  f"It can take up to {PREPARATION_SECONDS} seconds.")
        print(f"Largest possible cost ₹{rupees(most):.2f}, cap ₹{options.cap_inr}, before tax.")
        if ask(f"Type {CONFIRMATION} to continue: ") != CONFIRMATION:
            print("Stopped. Nothing was sent.")
            return 2
        if provider.pass_command:
            try:
                token = get_pass(provider)
            except (OSError, subprocess.SubprocessError):
                print(f"{company} sign-in did not work. Run: {provider.sign_in}. "
                      "Nothing was sent.")
                return 2
        else:
            token = ask_secret(f"Paste the {company} key (hidden): ").strip()
        try:
            ObservedPost(hostname=BEDROCK_INDIA_HOST, token=token, request_sha256="0" * 64)
        except ValueError:
            print("That does not look like a key. Nothing was sent.")
            return 2
        exchange = live_exchange(token, provider)
        prepare = prepare and live_preparation(token)
    path, save = results_file(folder, options.live, provider, options.claims)
    report = run(claims, exchange, options.cap_inr, save, provider=provider,
                 prepare=prepare)
    ready = report["preparation"]
    if ready:
        print(f"Preparation  {'ready' if ready['ready'] else 'FAIL'}  {ready['seconds']}s")
        if ready["refusal"]:
            print(f"        {company}'s reason: {ready['refusal']}")
    for item in report["results"]:
        print(f"{item['claim']}  {'pass' if item['passed'] else 'FAIL'}  "
              f"{item['seconds']}s  {item['problem'] or ''}".rstrip())
        if item["refusal"]:
            print(f"        {company}'s reason: {item['refusal']}")
    print(f"\n{report['correct']} of {len(claims)} correct, counting late answers.")
    print(f"{report['verdict']}: {report['passed']} of {len(claims)} passed. "
          f"Cost at most ₹{report['spent_at_most_inr']:.2f} before tax.")
    if report["stopped"]:
        print(f"Stopped early: {report['stopped']}.")
    if not options.live:
        print(f"REHEARSAL: canned answers, {company} was not contacted, nothing was charged.")
    print(f"Saved to {path}")
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
