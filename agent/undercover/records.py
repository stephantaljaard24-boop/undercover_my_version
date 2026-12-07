"""The typed answers the backend gives the agent, and what it asks with."""

from typing import Literal

from pydantic import BaseModel, Field


class Decision(BaseModel):
    decision: str
    payout: str


class NewDecision(BaseModel):
    """A decision to record, with who made it."""

    decision: str
    payout: str
    explanation: str
    policy_section: str
    decided_by: str


class Payment(BaseModel):
    amount: str


class SignOff(BaseModel):
    signed_off_by: str


class Claim(BaseModel):
    """A claim as the agent works it: where it stands, and what has happened."""

    claim_id: str
    policy_id: str
    customer_id: str
    status: str
    thread_id: str | None = None
    decision: Decision | None = None
    sign_off: SignOff | None = None
    payment: Payment | None = None


class ClaimedItem(BaseModel):
    description: str
    amount: str


class ClaimFacts(BaseModel):
    """What a claim says in short, which is all that is kept in the agent's memory:
    not the story, and not the documents."""

    claim_id: str
    summary: str
    claim_type: str
    incident_date: str
    incident_location: str
    items: list[ClaimedItem]


class Source(BaseModel):
    """The file of the context layer that a lookup came from."""

    file: str
    system: str
    owner: str
    reviewed: str


class Configuration(BaseModel):
    """A version of what the claim agent works with."""

    version: int
    instructions: str
    model: str
    effort: str


class RunStart(BaseModel):
    """What a run is recorded with: claim agents at once, the configuration's
    version, and the model and effort used."""

    agents: int
    version: int
    model: str
    effort: str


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


class NewEvaluation(BaseModel):
    """An evaluation that has just been recorded, with the copies it works."""

    run_id: str
    claim_ids: list[str]


class QueuedClaim(BaseModel):
    """A claim in the queue: when it came in, and where it stands."""

    claim_id: str
    submitted_on: str
    status: str
