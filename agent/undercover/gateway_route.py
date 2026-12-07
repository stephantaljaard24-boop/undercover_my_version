"""The route through the AgentCore Gateway: every call is signed, so the Gateway's
Policy sees it."""

from collections.abc import Mapping
from typing import Any

import httpx
from mcp.shared.exceptions import McpError

from agent.undercover import mcp_calls
from agent.undercover.tool_route import TARGETS, GatewayRefused, as_text, gateway_name

# The amounts the Gateway's tools take as numbers, which its Policy reads as decimals.
AMOUNTS = {"amount", "paid_by_others", "hours"}


def as_numbers(value: Any) -> Any:
    """The arguments with each amount as a number, the one place a float is made.
    Every amount is already to the cent."""
    if isinstance(value, dict):
        return {
            key: float(item) if key in AMOUNTS else as_numbers(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [as_numbers(item) for item in value]
    return value


class GatewayRoute:
    """Calls every tool through the Gateway at a URL, signed by the auth."""

    def __init__(self, url: str, auth: httpx.Auth):
        self.url = url
        self.auth = auth

    def call(self, name: str, arguments: Mapping[str, Any]) -> str:
        try:
            text = mcp_calls.call_tool(
                self.url, name, as_numbers(dict(arguments)), self.auth
            )
        except McpError as error:
            raise GatewayRefused(error.error.message) from error
        return as_text(text)

    def name_of(self, operation: str) -> str:
        """The Gateway's name for a tool that is on it, and any other name as it is."""
        return gateway_name(operation) if operation in TARGETS else operation
