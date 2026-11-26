"""The typed answers the backend gives the agent, and what it asks with."""

from typing import Literal

from pydantic import BaseModel, Field

from agent.harness.todos import TodoItem


class Decision(BaseModel):
    decision: str
    payout: str


class Payment(BaseModel):
    amount: str


class SignOff(BaseModel):
    signed_off_by: str


class Claim(BaseModel):
    """A claim as the agent works it: where it stands, and what has happened."""

    claim_id: str
    status: str
    thread_id: str | None = None
    decision: Decision | None = None
    sign_off: SignOff | None = None
    payment: Payment | None = None


class StartedClaim(BaseModel):
    """A claim that has just been started, with the thread its work is saved on."""

    claim_id: str
    thread_id: str


Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]


class PayoutLine(BaseModel):
    """One covered item or expense on a claim."""

    description: str = Field(description="What the item or expense is")
    amount: str = Field(
        description="The total claimed for the line in US dollars before any limits, "
        'such as "245.00". For several items, the total for all of them'
    )
    quantity: int = Field(
        description="How many separate items the line holds, such as 3 for three "
        "shirts. A pair or a set is one item. Use 1 when it does not apply"
    )
    kind: Literal[
        "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
    ] = Field(
        description="item: a belonging, or a pair or set that counts as one item. "
        "electronics: only a phone, tablet, laptop, camera or its lens, e-reader or "
        "smartwatch; any other device is an item. cash: cash that was lost or stolen. "
        "expense: any other cost with a receipt, such as a medical bill, a meal, a "
        "taxi, a fee or a prepaid trip cost. hotel: a hotel during a trip delay. "
        "meals_without_receipts: meals during a trip delay with no receipts"
    )
    nights: int = Field(description="For a hotel, the number of nights, else 0")
    hours: str = Field(
        description="For meals without receipts, the length of the delay in hours, "
        'such as "30", else "0"'
    )


class CalculationStep(BaseModel):
    step: str
    amount: str


class PayoutCalculation(BaseModel):
    """The payout the rules give, and the calculation behind it."""

    calculation: list[CalculationStep]
    payout: str
    needs_sign_off: bool


class QueuedClaim(BaseModel):
    """A claim in the queue, as one line."""

    claim_id: str
    claim_type: str
    submitted_on: str
    amount_claimed: str
    summary: str
    status: str


class RunState(BaseModel):
    """A run of the queue agent: its cap, its to-do list and what it has started."""

    run_id: int
    claim_limit: int
    finished: bool
    todos: list[TodoItem]
    started: list[str]
