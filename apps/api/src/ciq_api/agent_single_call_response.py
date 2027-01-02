"""Inactive synchronous-response observations and final clinical validation.

The original custody must associate these bytes with its own issued exchange.
The provider ID is OBSERVED, never compared with a copy of itself as proof of
identity. These pure helpers cannot establish provenance or permit publication.
The captured decoder's independent expected-ID requirement is unchanged.
"""

import hashlib
from uuid import UUID

from pydantic import Field

from ciq_api.agent_bedrock_response import parse_bedrock_message
from ciq_api.agent_brief_answer import complete_brief_answer
from ciq_api.agent_contracts import (
    AgentCandidate,
    AgentContext,
    AgentContractError,
    AgentInput,
    Digest,
    ImmutableContract,
    validate_candidate,
)
from ciq_api.agent_one_shot import BRIEF_PROFILES, CORTEX_PROFILE, require_permitted_claim
from ciq_api.agent_provider_response import _parse_response
from ciq_api.agent_single_call_journal import ReportedTokenUsage
from ciq_api.agent_snapshot_tools import select_captured_snapshot

ERROR = "single_call_response_unavailable"


class SingleCallObservation(ImmutableContract):
    response_sha256: Digest = Field(repr=False)
    provider_run_id: str = Field(repr=False)
    reported_usage: ReportedTokenUsage


class SingleCallFinal(ImmutableContract):
    observation: SingleCallObservation = Field(repr=False)
    candidate: AgentCandidate = Field(repr=False)


def _envelope(raw, profile):
    """Return (run ID, reported usage, final texts); texts is None if not a final answer."""
    unknown = ReportedTokenUsage(input_tokens=None, output_tokens=None)
    if profile in BRIEF_PROFILES:  # The same message shape from both.
        message = parse_bedrock_message(raw)
        return message.id, ReportedTokenUsage(
            input_tokens=message.usage.input_tokens, output_tokens=message.usage.output_tokens,
        ), message.final_texts()
    if profile != CORTEX_PROFILE:
        raise ValueError(ERROR)
    _, response = _parse_response(raw)
    # Never resolve a tool, including a tool mixed with a valid final text.
    texts = None if any(content.type == "tool_use" for content in response.content) else [
        content.text for content in response.content if content.type == "text"
    ]
    return response.metadata.run_id, unknown, texts


def inspect_single_call_response(
    raw: bytes, *, profile: str = CORTEX_PROFILE,
) -> SingleCallObservation:
    """Observe a strict completed aggregate, before judging its clinical text.

    Malformed/failed envelopes have no trusted accounting projection. A valid
    envelope with an invalid clinical answer can still be recorded as observed.
    No reviewed mapping exists for Cortex's variable usage objects: both counts
    remain UNKNOWN, including reports that contain numeric zero. Claude's two
    documented counts are retained as reported. Neither is a billed cost.
    A refusal or cut-off answer is still observed, because it may be charged.
    """
    try:
        run_id, usage, _ = _envelope(raw, profile)
        if not all(32 <= ord(char) <= 126 for char in run_id):
            raise ValueError(ERROR)
        return SingleCallObservation(
            response_sha256=hashlib.sha256(raw).hexdigest(), provider_run_id=run_id,
            reported_usage=usage,
        )
    except Exception:
        raise AgentContractError(ERROR) from None


def decode_single_call_final(
    snapshot: AgentInput, current: AgentContext, operation_id: UUID, raw: bytes,
    *, profile: str = CORTEX_PROFILE,
) -> SingleCallFinal:
    """Final-only candidate from caller-associated bytes; no continuation or I/O.

    This entry does not invent an expected provider ID. Custody must keep the
    original exchange private and retain its digest before calling this helper.
    Current context is a trusted caller assertion, not a database access check.
    """
    try:
        snapshot = select_captured_snapshot(snapshot, current)
        if type(operation_id) is not UUID:
            raise ValueError(ERROR)
        require_permitted_claim(profile, current)
        observation = inspect_single_call_response(raw, profile=profile)
        _, _, texts = _envelope(raw, profile)
        if texts is None or len(texts) != 1:
            raise ValueError(ERROR)
        check = complete_brief_answer if profile in BRIEF_PROFILES else validate_candidate
        candidate = check(snapshot, current, operation_id, texts[0].encode("utf-8"))
        return SingleCallFinal(observation=observation, candidate=candidate)
    except Exception:
        raise AgentContractError(ERROR) from None
