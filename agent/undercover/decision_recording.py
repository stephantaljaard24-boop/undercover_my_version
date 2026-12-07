"""The claim graph's nodes that record a decision, wait for a sign-off and pay."""

from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage
from langgraph.types import interrupt

from agent.undercover.backend import Backend
from agent.undercover.claim_state import ClaimState
from agent.undercover.tool_route import GatewayRefused, ToolRoute, gateway_name

Node = Callable[..., dict[str, Any]]


def recording(backend: Backend) -> Node:
    """The node that records the decision, and asks the claims system if it needs a
    sign-off."""

    def record(state: ClaimState) -> dict[str, Any]:
        claim = backend.record_decision(
            state["claim_id"],
            state["decision"],
            state["payout"],
            state["explanation"],
            state["policy_section"],
        )
        needs = claim.status == "awaiting_sign_off"
        text = "Decision recorded."
        if needs:
            text += " The payment is waiting for a handler's sign-off."
        return {"messages": [AIMessage(text)], "needs_sign_off": needs}

    return record


def waiting_for_sign_off() -> Node:
    """The node that waits for a handler to sign off the payout, which the backend
    then pays."""

    def sign_off(state: ClaimState) -> dict[str, Any]:
        signed = interrupt(
            {
                "claim_id": state["claim_id"],
                "payout": state["payout"],
                "explanation": state["explanation"],
            }
        )
        text = f"Signed off by {signed['handler']}. Paid ${state['payout']}."
        return {"messages": [AIMessage(text)]}

    return sign_off


def paying(backend: Backend, route: ToolRoute) -> Node:
    """The node that pays the approved payout, which the claims system does once. A
    payment the Gateway refuses is recorded as its refusal, and a handler's sign-off
    then pays it."""

    def pay(state: ClaimState) -> dict[str, Any]:
        claim_id = state["claim_id"]
        arguments = {"claim_id": claim_id, "amount": state["payout"]}
        try:
            route.call(gateway_name("pay_claim"), arguments)
        except GatewayRefused as refused:
            backend.add_step(claim_id, "refusal", str(refused), refused_by="gateway")
            backend.hold_for_sign_off(claim_id)
            text = "The payment is waiting for a handler's sign-off."
            return {"messages": [AIMessage(text)], "needs_sign_off": True}
        return {"messages": [AIMessage(f"Paid ${state['payout']}.")]}

    return pay
