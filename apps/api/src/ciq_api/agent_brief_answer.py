"""Inactive short answer: the model writes little, the server supplies the rest.

The full candidate repeats identifiers, digests, lines and evidence references the
server already holds. Asking a model to retype them costs time and invites copying
errors. Here it states the decision figures and clauses, which must still match the
deterministic rules, and writes the explanation. Completion is not a repair: a
wrong figure, clause or reply code is refused, never corrected.
"""

import json
from typing import Annotated, get_args
from uuid import UUID

from pydantic import Field

from ciq_api.agent_contracts import (
    MAX_RESPONSE_BYTES,
    AgentBinding,
    AgentCandidate,
    AgentContext,
    AgentContractError,
    AgentInput,
    ImmutableContract,
    Label,
    Money,
    _unique_object,
    canonical_json,
    require_current,
    validate_candidate,
)
from ciq_api.assessment import calculate_rules, fingerprint
from ciq_api.contracts import Outcome


class BriefAnswer(ImmutableContract):
    # The lettered names fix the writing order. A provider-enforced answer follows the
    # schema's order, and our canonical JSON sorts names, so plain names would make the
    # model explain the outcome before giving it.
    reply_code: Annotated[str, Field(alias="a_reply_code", pattern=r"^[a-f0-9]{8}$")]
    outcome: Outcome = Field(alias="b_outcome")
    claimed_inr: Money | None = Field(alias="c_claimed_inr")
    payable_inr: Money | None = Field(alias="d_payable_inr")
    clause_ids: tuple[Label, ...] = Field(alias="e_clause_ids", max_length=40)
    # Unverified explanation, restricted to the clinical boundary and human review.
    # The minimum refuses filler such as the single word "placeholder".
    explanation: str = Field(alias="f_explanation", min_length=30, max_length=4000, repr=False)


# What the provider enforces. It fixes the shape only, and cannot express amounts'
# ranges or list lengths, so BriefAnswer still judges every reply. Keep it identical
# for every claim: a provider prepares each new schema once, and that can be slow.
BRIEF_SCHEMA = {
    "type": "object",
    "properties": {
        "a_reply_code": {"type": "string"},
        "b_outcome": {"type": "string", "enum": list(get_args(Outcome))},
        "c_claimed_inr": {"type": ["integer", "null"]},
        "d_payable_inr": {"type": ["integer", "null"]},
        "e_clause_ids": {"type": "array", "items": {"type": "string"}},
        "f_explanation": {"type": "string"},
    },
    "required": ["a_reply_code", "b_outcome", "c_claimed_inr", "d_payable_inr", "e_clause_ids",
                 "f_explanation"],
    "additionalProperties": False,
}


def reply_code(binding: AgentBinding, operation_id: UUID) -> str:
    """Short check that a reply belongs to this exact request. It proves no identity."""
    return fingerprint({
        "binding": binding.model_dump(mode="json"), "operation_id": str(operation_id),
    })[:8]


def complete_brief_answer(
    snapshot: AgentInput, current: AgentContext, operation_id: UUID, raw: bytes,
) -> AgentCandidate:
    """Check a short answer, add the server's own fields and apply the full validation."""
    require_current(snapshot, current)
    try:
        if type(raw) is not bytes or len(raw) > MAX_RESPONSE_BYTES:
            raise ValueError("response_bound")
        brief = BriefAnswer.model_validate(json.loads(raw, object_pairs_hook=_unique_object))
    except (ValueError, TypeError, RecursionError):
        raise AgentContractError("invalid_agent_response") from None
    if brief.reply_code != reply_code(snapshot.binding, operation_id):
        raise AgentContractError("response_binding_mismatch")
    facts, policy = snapshot.snapshots()
    result = calculate_rules(
        snapshot.binding.request_id, facts,
        {key: policy[key] for key in ("product_id", "version", "rules")},
    )
    if sorted(brief.clause_ids) != sorted(set(result["clause_ids"])):
        raise AgentContractError("citation_mismatch")
    evidence = {(ref.kind, ref.source_id): ref.model_dump(mode="json")
                for ref in snapshot.evidence()}
    completed = {
        "binding": snapshot.binding.model_dump(mode="json"), "run_id": str(operation_id),
        # The model's own figures, so the validation below still judges them.
        "outcome": brief.outcome, "claimed_inr": brief.claimed_inr,
        "payable_inr": brief.payable_inr, "explanation": brief.explanation,
        "lines": [{
            **{key: line[key] for key in ("item", "claimed_inr", "payable_inr", "deduction_inr")},
            "citations": [evidence[(c["type"], c["id"])] for c in line["citations"]],
        } for line in (result["payable"] or {"lines": []})["lines"]],
        "citations": [evidence[("record", snapshot.binding.request_id)],
                      *(evidence[("clause", clause)] for clause in brief.clause_ids)],
    }
    return validate_candidate(
        snapshot, current, operation_id, canonical_json(completed).encode("utf-8"))
