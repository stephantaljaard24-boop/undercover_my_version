"""The claim graph's nodes that record a decision, wait for a sign-off and pay."""

from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import interrupt

from agent.undercover.backend import Backend
from agent.undercover.backend_connection import Refused
from agent.undercover.claim_state import ClaimState
from agent.undercover.records import NewDecision
from agent.undercover.tool_route import GatewayRefused, ToolRoute, gateway_name

Node = Callable[..., dict[str, Any]]

UNPROCESSABLE = 422
SECTION_14 = "Claims manual section 14"
# How many times the model may be sent back to put a record right.
MAX_REFUSALS = 2


def section_14_refusal(refused: Refused) -> bool:
    """True if the claims system refused a record for what claims manual section 14
    asks of it, which the agent can put right."""
    return refused.status_code == UNPROCESSABLE and SECTION_14 in refused.reason


def recording(backend: Backend) -> Node:
    """The node that records the decision, and asks the claims system if it needs a
    sign-off. A record the system refuses under claims manual section 14 goes back to
    the model with the reason, to be put right, up to MAX_REFUSALS times."""

    def record(state: ClaimState) -> dict[str, Any]:
        try:
            decision = NewDecision(
                decision=state["decision"],
                payout=state["payout"],
                explanation=state["explanation"],
                policy_section=state["policy_section"],
                decided_by=state["decided_by"],
            )
            claim = backend.record_decision(state["claim_id"], decision)
        except Refused as refused:
            refusals = state.get("refusals", 0) + 1
            calls = getattr(state["messages"][-1], "tool_calls", None)
            if not section_14_refusal(refused) or refusals > MAX_REFUSALS or not calls:
                raise
            # The decision was the model's tool call, so the refusal is its answer.
            answer = ToolMessage(
                refused.reason, tool_call_id=calls[0]["id"], status="error"
            )
            return {"messages": [answer], "refused": True, "refusals": refusals}
        needs = claim.status == "awaiting_sign_off"
        text = "Decision recorded."
        if needs:
            text += " The payment is waiting for a handler's sign-off."
        return {
            "messages": [AIMessage(text)],
            "needs_sign_off": needs,
            "refused": False,
        }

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
