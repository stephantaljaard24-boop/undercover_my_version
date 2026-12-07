"""What a route is: a way for the claim agent's tools to reach the app and the
context layer, and the refusals a call can end in."""

import json
from collections.abc import Mapping
from typing import Any, Protocol

from langchain_core.tools import ToolException

APP = "undercover-app"
CONTEXT = "undercover-context"
SEPARATOR = "___"

# The target each tool of the claim agent is on.
TARGETS = {
    "get_claim": APP,
    "get_policy": APP,
    "get_customer": APP,
    "calculate_payout": APP,
    "pay_claim": APP,
    "lookup_term": CONTEXT,
    "describe_fields": CONTEXT,
    "get_plan": CONTEXT,
    "get_claim_rules": CONTEXT,
    "search_reference_data": CONTEXT,
    "search_documents": CONTEXT,
    "read_section": CONTEXT,
}


class ToolRefused(ToolException):
    """The app or the context layer turned a call down, and said why."""


class GatewayRefused(ToolException):
    """The Gateway's Policy turned a call down."""

    OPENING = "The Gateway refused this call: "

    def __init__(self, reason: str):
        super().__init__(f"{self.OPENING}{reason}")


def gateway_name(operation: str) -> str:
    """The name the Gateway gives a tool: its target, then the operation."""
    return f"{TARGETS[operation]}{SEPARATOR}{operation}"


def operation_of(name: str) -> str:
    """The operation of a Gateway's tool name."""
    return name.rsplit(SEPARATOR, maxsplit=1)[-1]


def target_of(name: str) -> str:
    """The target of a Gateway's tool name."""
    return name.split(SEPARATOR, maxsplit=1)[0]


def as_text(raw: str) -> str:
    """A JSON answer laid out one way, so that each route gives the same text."""
    try:
        return json.dumps(json.loads(raw), indent=2)
    except ValueError:
        return raw


class ToolRoute(Protocol):
    """Calls the tools of the app and of the context layer by their Gateway names."""

    def call(self, name: str, arguments: Mapping[str, Any]) -> str:
        """Call a tool and give its answer as text. A refusal raises ToolRefused
        or GatewayRefused."""
        ...

    def name_of(self, operation: str) -> str:
        """What a step calls an operation on this route."""
        ...
