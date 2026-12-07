"""The route that goes straight to the app with the agent's key, and to the context
layer over MCP with no signing."""

from collections.abc import Callable, Mapping
from typing import Any

from agent.undercover import mcp_calls
from agent.undercover.backend import Backend
from agent.undercover.records import PayoutLine
from agent.undercover.tool_route import CONTEXT, as_text, operation_of, target_of


class DirectRoute:
    """Calls the app through the backend's client, and the context layer at a URL."""

    def __init__(self, backend: Backend, context_url: str):
        self.backend = backend
        self.context_url = context_url
        self.app: dict[str, Callable[..., str]] = {
            "get_claim": backend.claim_text,
            "get_policy": backend.policy_text,
            "get_customer": backend.customer_text,
            "calculate_payout": self.calculate_payout,
            "pay_claim": self.pay_claim,
        }

    def call(self, name: str, arguments: Mapping[str, Any]) -> str:
        operation = operation_of(name)
        if target_of(name) == CONTEXT:
            text = mcp_calls.call_tool(self.context_url, operation, dict(arguments))
        else:
            text = self.app[operation](**arguments)
        return as_text(text)

    def name_of(self, operation: str) -> str:
        return operation

    def calculate_payout(
        self, claim_id: str, benefit: Any, lines: list[dict], paid_by_others: str
    ) -> str:
        result = self.backend.calculate_payout(
            claim_id, benefit, [PayoutLine(**line) for line in lines], paid_by_others
        )
        return result.model_dump_json()

    def pay_claim(self, claim_id: str, amount: str) -> str:
        return self.backend.pay(claim_id, amount).model_dump_json()
