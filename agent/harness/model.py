"""The chat model: which one, what a call of it used, and which failures pass."""

import os
from dataclasses import dataclass
from decimal import Decimal

from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
DEFAULT_EFFORT = "low"
NO_EFFORT = "none"
TIMEOUT = 60
# The failures that pass: a caller can wait them out and try the same work again.
BUSY = (ModelRateLimitError, ModelTimeoutError)


@dataclass(frozen=True)
class ModelChoice:
    """The model to call, and its reasoning effort, "none" when none is set."""

    name: str
    effort: str


@dataclass(frozen=True)
class Usage:
    """The tokens and the cost of one model call, as OpenRouter reports them."""

    input_tokens: int
    output_tokens: int
    cost: Decimal


def chosen_model() -> ModelChoice:
    """The model in MODEL_NAME with no effort set, or GPT-6 Luna at low effort."""
    if name := os.getenv("MODEL_NAME"):
        return ModelChoice(name, NO_EFFORT)
    return ModelChoice(DEFAULT_MODEL, DEFAULT_EFFORT)


def chat_model() -> ChatOpenAI:
    """Return the chosen model on OpenRouter.

    The client doesn't retry, because whoever runs the model does.
    """
    choice = chosen_model()
    return ChatOpenAI(
        model=choice.name,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if choice.effort == NO_EFFORT else choice.effort,
        timeout=TIMEOUT,
        max_retries=0,
    )


def usage_of(reply: AIMessage) -> Usage:
    """What the call behind a reply used. A reply with no figures used nothing."""
    used = reply.response_metadata.get("token_usage") or {}
    return Usage(
        used.get("prompt_tokens", 0),
        used.get("completion_tokens", 0),
        Decimal(str(used.get("cost") or 0)),
    )
