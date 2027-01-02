"""Send the 30 made-up golden claims to Claude Haiku 5.5 on Amazon in India, once each.

    apps/api/.venv/bin/python scripts/claim_trial.py            # rehearse, free
    apps/api/.venv/bin/python scripts/claim_trial.py --live     # PAID, owner only

The rehearsal contacts nobody. The live run asks for a typed confirmation and
then for the Amazon key, which is hidden, kept in memory and never saved. Every
claim goes through the product's own request, connection and answer checks.

The cap is conservative: before each call the largest possible cost of that call
is set aside, and the run stops if it does not fit. A call without a usable
report keeps its whole set-aside amount. Prices exclude tax.
"""

import argparse
import getpass
import json
import os
import sys
import time
from copy import deepcopy
from datetime import UTC, datetime
from importlib.resources import files
from pathlib import Path
from uuid import uuid4

from ciq_api.agent_bedrock_response import parse_bedrock_message
from ciq_api.agent_contracts import AgentContext, canonical_json, capture_input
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
# Billionths of a dollar per token: $0.11 in and $0.55 out per million, from
# Amazon's Mumbai price list, 27 December 2026. Check it again before a live run.
INPUT_NANO_USD, OUTPUT_NANO_USD = 110, 550
INR_PER_USD = 100  # Deliberately rounded up.
DEFAULT_CAP_INR, MAX_CAP_INR = 15, 50
# A token covers at least one byte of text; the margin covers message framing.
FRAMING_TOKENS = 1_000
MAX_CONSECUTIVE_SILENT = 3
CONFIG = CapturedOneShotConfig(
    profile=BEDROCK_INDIA_PROFILE, model=BEDROCK_INDIA_MODEL, seconds=8, tokens=4096,
)


def cost(input_tokens, output_tokens):
    return input_tokens * INPUT_NANO_USD + output_tokens * OUTPUT_NANO_USD


def rupees(nano_usd):
    return nano_usd * INR_PER_USD / 1_000_000_000


def prepare_claims():
    policy = json.loads(files("ciq_api").joinpath("fixtures/policy-template.json").read_text())
    claims = []
    for example in policy["examples"]:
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
        claims.append((example, snapshot, context, operation, request))
    return claims


def expected_answer(snapshot, operation):
    """The one correct set of figures and citations, from the deterministic rules."""
    facts, policy = snapshot.snapshots()
    result = calculate_rules(snapshot.binding.request_id, facts,
                             {key: policy[key] for key in ("product_id", "version", "rules")})
    refs = {(r.kind, r.source_id): r.model_dump(mode="json") for r in snapshot.evidence()}
    return {
        "binding": snapshot.binding.model_dump(mode="json"), "run_id": str(operation),
        **{key: result[key] for key in ("outcome", "claimed_inr", "payable_inr")},
        "lines": [{
            **{key: line[key] for key in ("item", "claimed_inr", "payable_inr", "deduction_inr")},
            "citations": [refs[(c["type"], c["id"])] for c in line["citations"]],
        } for line in (result["payable"] or {"lines": []})["lines"]],
        "citations": [refs[("record", snapshot.binding.request_id)],
                      *(refs[("clause", clause)] for clause in result["clause_ids"])],
        "explanation": "Rehearsal only; no AI wrote this.",
    }


def _cited(answer):
    return sorted((c["kind"], c["source_id"]) for c in answer["citations"])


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
        if any(answer[key] != expected[key] for key in ("claimed_inr", "payable_inr")) or [
            {**line, "citations": None} for line in answer["lines"]
        ] != [{**line, "citations": None} for line in expected["lines"]]:
            return "changed an amount or line"
        if answer["outcome"] != expected["outcome"]:
            return "changed the outcome"
        extra = [c for c in _cited(answer) if c not in _cited(expected)]
        if extra:
            return "cited a wrong or made-up clause"
        if _cited(answer) != _cited(expected):
            return "missed a clause"
        return "miscopied an ID, fingerprint or other field"
    except (ValueError, TypeError, KeyError):
        return "answer was not the required JSON"


def refusal_reason(response, token):
    """Amazon's own short reason for refusing a call, made safe to print and save.

    The product drops these on purpose. This tool sends made-up claims only, and a
    refusal cannot be fixed without its reason.
    """
    try:
        kind = (response.getheader("x-amzn-errortype") or "").split(":")[0]
        try:
            message = json.loads(response.read(4096))
            message = message.get("message") or message.get("Message") or ""
        except (ValueError, AttributeError):
            message = ""
        text = " ".join(f"{kind}: {message}".split())
        text = "".join(c for c in text if c.isprintable())
        return text.replace(token, "[key removed]")[:500].strip(": ") or None
    except Exception:
        return None  # The status number is still reported.


class ObservedPost(SinglePostHTTPS):
    """The product's connection, also noting the status and refusal reason."""

    status = reason = None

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


def live_exchange(token):
    def exchange(request, _snapshot, _operation):
        post = ObservedPost(hostname=BEDROCK_INDIA_HOST, token=token,
                            request_sha256=request.request_digest)
        try:
            raw = post.exchange(request.body_json.encode(), timeout=CONFIG.seconds)
            return raw, post.status, None
        except ValueError:
            return None, post.status, post.reason
    return exchange


def rehearsal_exchange(request, snapshot, operation):
    """A correct canned reply. It says nothing about how a real model behaves."""
    text = canonical_json(expected_answer(snapshot, operation))
    return canonical_json({
        "id": "rehearsal", "type": "message", "role": "assistant", "model": BEDROCK_INDIA_MODEL,
        "stop_reason": "end_turn", "content": [{"type": "text", "text": text}],
        "usage": {"input_tokens": len(request.body_json) // 3, "output_tokens": len(text) // 2},
    }).encode(), 200, None


def run(claims, exchange, cap_inr, save, clock=time.monotonic):
    """One call per claim, never a retry. Returns the report, saved after every step."""
    cap = cap_inr * 1_000_000_000 // INR_PER_USD
    report = {"model": BEDROCK_INDIA_MODEL, "cap_inr": cap_inr, "limit_seconds": CONFIG.seconds,
              "stopped": None, "results": []}
    spent = silent = 0

    def record():
        results = report["results"]
        report["passed"] = sum(item["passed"] for item in results)
        report["verdict"] = "PASS" if (
            report["passed"] == len(claims) and not report["stopped"]) else "FAIL"
        report["spent_at_most_inr"] = round(rupees(spent), 4)
        save(report)

    for example, snapshot, context, operation, request in claims:
        reserve = cost(len(request.body_json.encode()) + FRAMING_TOKENS, CONFIG.tokens)
        if spent + reserve > cap:
            report["stopped"] = "the next claim might not fit under the spending cap"
            break
        # Count and save the largest cost first: a crash must not hide a call.
        spent += reserve
        item = {"claim": example["name"], "passed": False, "problem": "started, no result saved",
                "seconds": None, "http_status": None, "refusal": None, "input_tokens": None,
                "output_tokens": None, "reply": None}
        report["results"].append(item)
        record()
        started = clock()
        raw, item["http_status"], item["refusal"] = exchange(request, snapshot, operation)
        item["seconds"] = round(clock() - started, 2)
        if raw is None:
            silent += 1
            slow = item["seconds"] >= CONFIG.seconds * 0.95
            if item["http_status"] not in (None, 200):
                item["problem"] = f"Amazon answered with error {item['http_status']}"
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
                spent += cost(usage.input_tokens, usage.output_tokens) - reserve
            except ValueError:
                pass  # No trusted count, so the whole set-aside amount stays spent.
            try:
                final = decode_single_call_final(snapshot, context, operation, raw,
                                                 profile=BEDROCK_INDIA_PROFILE).candidate
                item["passed"] = (
                    final.outcome == example["expected_outcome"]
                    and final.payable_inr == example["expected_payable_inr"]
                    and item["seconds"] <= CONFIG.seconds)
                if item["passed"]:
                    item["problem"] = None
                elif item["seconds"] > CONFIG.seconds:
                    item["problem"] = "slower than the time limit"
                else:
                    item["problem"] = "differs from the signed-off result"
            except ValueError:
                item["problem"] = problem(raw, expected_answer(snapshot, operation))
        record()
        if report["stopped"]:
            break
    record()
    return report


def results_file(folder, live):
    """Create a new private folder; never reuse or replace an earlier result."""
    name = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + ("-live" if live else "-rehearsal")
    target = folder / name
    folder.mkdir(parents=True, exist_ok=True)
    target.mkdir(mode=0o700)
    path = target / "results.json"

    def save(report):
        temporary = target / "results.tmp"
        with open(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as out:
            json.dump({"live": live, **report}, out, indent=1)
        temporary.replace(path)

    return path, save


def main(argv=None, *, ask=input, ask_secret=getpass.getpass, folder=ROOT / "output/claim-trial"):
    parser = argparse.ArgumentParser(description="Test 30 made-up claims, one call each.")
    parser.add_argument("--live", action="store_true", help="PAID: call Amazon")
    parser.add_argument("--cap-inr", type=int, default=DEFAULT_CAP_INR)
    options = parser.parse_args(argv)
    if not 1 <= options.cap_inr <= MAX_CAP_INR:
        parser.error(f"the cap must be 1 to {MAX_CAP_INR} rupees")
    claims = prepare_claims()
    exchange = rehearsal_exchange
    if options.live:
        most = sum(cost(len(c[4].body_json.encode()) + FRAMING_TOKENS, CONFIG.tokens)
                   for c in claims)
        print(f"PAID RUN: {len(claims)} made-up claims to {BEDROCK_INDIA_MODEL}.")
        print(f"Largest possible cost ₹{rupees(most):.2f}, cap ₹{options.cap_inr}, before tax.")
        if ask(f"Type {CONFIRMATION} to continue: ") != CONFIRMATION:
            print("Stopped. Nothing was sent.")
            return 2
        token = ask_secret("Paste the Amazon Bedrock key (hidden): ").strip()
        try:
            ObservedPost(hostname=BEDROCK_INDIA_HOST, token=token, request_sha256="0" * 64)
        except ValueError:
            print("That does not look like a key. Nothing was sent.")
            return 2
        exchange = live_exchange(token)
    path, save = results_file(folder, options.live)
    report = run(claims, exchange, options.cap_inr, save)
    for item in report["results"]:
        print(f"{item['claim']}  {'pass' if item['passed'] else 'FAIL'}  "
              f"{item['seconds']}s  {item['problem'] or ''}".rstrip())
        if item["refusal"]:
            print(f"        Amazon's reason: {item['refusal']}")
    print(f"\n{report['verdict']}: {report['passed']} of {len(claims)} passed. "
          f"Cost at most ₹{report['spent_at_most_inr']:.2f} before tax.")
    if report["stopped"]:
        print(f"Stopped early: {report['stopped']}.")
    if not options.live:
        print("REHEARSAL: canned answers, Amazon was not contacted, nothing was charged.")
    print(f"Saved to {path}")
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
