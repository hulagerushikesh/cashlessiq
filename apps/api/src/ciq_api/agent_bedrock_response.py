"""Inactive decoder for one complete Claude message from Amazon or Anthropic; no I/O.

Parsing does not authenticate a transport, authorize work or validate clinical
text. Message replies carry optional fields that vary by model and may grow, so
unknown fields are ignored and never used. Every field used here is strict.
"""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ciq_api.agent_provider_response import (
    MAX_PROVIDER_RESPONSE_BYTES,
    _invalid_constant,
    _unique,
)

ERROR = "bedrock_response_unavailable"
_Count = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]


class _Reported(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True, hide_input_in_errors=True)


class _Usage(_Reported):
    input_tokens: _Count
    output_tokens: _Count


class _Block(_Reported):
    type: str = Field(min_length=1, max_length=64)
    text: str | None = Field(default=None, max_length=128_000, repr=False)


class BedrockMessage(_Reported):
    id: str = Field(min_length=1, max_length=200, repr=False)
    type: Literal["message"]
    role: Literal["assistant"]
    # A reply naming any other model is refused, not silently accepted.
    model: Literal[
        "claude-haiku-5-5", "anthropic.claude-haiku-5-5", "in.anthropic.claude-haiku-5-5",
    ]
    stop_reason: str = Field(min_length=1, max_length=64)
    # A refusal may arrive with no content at all.
    content: tuple[_Block, ...] = Field(max_length=10, repr=False)
    usage: _Usage

    def final_texts(self):
        """Texts of a normally finished answer, else None. Thinking is never searched."""
        if self.stop_reason != "end_turn" or any(
            block.type not in ("text", "thinking") for block in self.content
        ):
            return None
        return [block.text or "" for block in self.content if block.type == "text"]


def parse_bedrock_message(raw: bytes) -> BedrockMessage:
    """One strict JSON object, with no duplicate keys, repair or partial reply."""
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_PROVIDER_RESPONSE_BYTES:
        raise ValueError(ERROR)
    return BedrockMessage.model_validate(json.loads(
        raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_invalid_constant,
    ))
