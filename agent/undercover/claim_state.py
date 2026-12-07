"""What the claim graph keeps for one claim, and the decision the model gives."""

from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage
from langgraph.graph.message import add_messages
from pydantic import BaseModel, Field


class ClaimState(TypedDict):
    """What the graph keeps for one claim. The checkpointer saves it after each step."""

    messages: Annotated[list[AnyMessage], add_messages]
    claim_id: str
    decision: str
    payout: str
    explanation: str
    policy_section: str
    # Who or what made the decision: the agent with its version, or the security check.
    decided_by: str
    flagged: bool
    # The claims system refused the record, and how often it has.
    refused: bool
    refusals: int
    needs_sign_off: bool
    model_calls: int


class ClaimDecision(BaseModel):
    """A claims handler's decision on one claim."""

    explanation: str = Field(
        description="2-3 sentences to explain the decision in plain business English"
    )
    policy_section: str = Field(
        description='The section of the policy it relies on, such as "3. Trip Delay"'
    )
    decision: Literal["approve", "decline", "refer"]
    payout: str = Field(
        pattern=r"^\d+(\.\d{1,2})?$",
        description='The amount to pay in US dollars, such as "420.00", or "0.00" for '
        "a decline or a referral",
    )


def initial_input(claim_id: str) -> dict[str, Any]:
    """The state a claim's thread starts with."""
    return {
        "messages": [HumanMessage(f"Decide claim {claim_id}.")],
        "claim_id": claim_id,
        "model_calls": 0,
        "refused": False,
        "refusals": 0,
    }
