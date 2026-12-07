"""The shapes of what the API takes and returns. Amounts are exact dollars."""

import json
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    Field,
    PlainSerializer,
    ValidationInfo,
    field_validator,
    model_validator,
)

CENT = Decimal("0.01")

Money = Annotated[
    Decimal,
    PlainSerializer(lambda d: str(d.quantize(CENT)), return_type=str),
]

Status = Literal[
    "waiting", "in_progress", "awaiting_sign_off", "decided", "needs_handler"
]
Verdict = Literal["approve", "decline", "refer"]
StepKind = Literal[
    "tool_call",
    "tool_result",
    "reply",
    "error",
    "lookup",
    "memory_search",
    "memory_save",
    "refusal",
]


class Item(BaseModel):
    description: str
    category: str
    amount: Money


class Document(BaseModel):
    name: str
    type: str
    content: str


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    claim_type: str
    submitted_on: date
    incident_date: date
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: Money
    documents: list[Document]


class CalcStep(BaseModel):
    step: str
    amount: Money


SECTION_14 = "Claims manual section 14: a decision record needs"
NEEDS = {
    "explanation": "a reason in plain language",
    "policy_section": "the section relied on",
    "decided_by": "who or what made the decision",
}


class Calculation(BaseModel):
    """How a payout was worked out: the lines of the calculation and the payout."""

    lines: list[CalcStep]
    payout: Money


class Decision(BaseModel):
    decision: Verdict
    payout: Money
    explanation: str
    policy_section: str
    # Who or what made the decision, such as the agent with its version.
    decided_by: str

    @field_validator("explanation", "policy_section", "decided_by")
    @classmethod
    def check_given(cls, value: str, info: ValidationInfo) -> str:
        if not value.strip():
            raise ValueError(f"{SECTION_14} {NEEDS[str(info.field_name)]}")
        return value

    @model_validator(mode="after")
    def check_payout(self) -> Self:
        self.payout = self.payout.quantize(CENT, rounding=ROUND_HALF_UP)
        if self.decision == "approve" and self.payout <= 0:
            raise ValueError(f"{SECTION_14} a payout above zero for an approval")
        if self.decision != "approve" and self.payout != 0:
            raise ValueError(f"{SECTION_14} a payout of zero for a decline or referral")
        return self


class RecordedDecision(Decision):
    """A decision as stored: its calculation (none for a decline or a referral), when
    it was made, the manual's version and the approval limit it was recorded under."""

    approval_limit: Money
    calculation: Calculation | None
    decided_at: datetime
    manual_version: str

    @field_validator("calculation", mode="before")
    @classmethod
    def read_calculation(cls, value: object) -> object:
        """The calculation is kept as JSON text."""
        return json.loads(value) if isinstance(value, str) else value


class Amount(BaseModel):
    amount: Money


class SignOff(BaseModel):
    handler_id: str
    signed_off_by: str
    signed_off_at: datetime


class Payment(BaseModel):
    amount: Money
    signed_off_by: str | None = None
    signed_off_at: datetime | None = None


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    can_approve_over_limit: bool


class ClaimDetail(Claim):
    status: Status
    thread_id: str | None
    decision: RecordedDecision | None
    sign_off: SignOff | None
    payment: Payment | None


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    submitted_on: date
    amount_claimed: Money
    status: Status
    decision: Verdict | None
    payout: Money | None


class Trip(BaseModel):
    destination: str
    departs_on: date
    returns_on: date
    trip_cost: Money


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: date
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    claim_id: str
    filed_on: date
    incident_date: date
    claim_type: str
    summary: str
    outcome: str
    amount_paid: Money


class Customer(BaseModel):
    customer_id: str
    name: str
    customer_since: date
    previous_claims: list[PreviousClaim]


Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]
LineKind = Literal[
    "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
]


class PayoutLine(BaseModel):
    description: str
    amount: Money
    quantity: Annotated[int, Field(ge=1)]
    kind: LineKind
    nights: Annotated[int, Field(ge=0)]
    hours: Annotated[Decimal, Field(ge=0)]


class PayoutRequest(BaseModel):
    benefit: Benefit
    lines: list[PayoutLine]
    paid_by_others: Money


class PayoutCalculation(BaseModel):
    calculation: list[CalcStep]
    payout: Money
    needs_sign_off: bool


class Source(BaseModel):
    """Where a file of the context layer came from."""

    file: str
    system: str
    owner: str
    reviewed: str


class Step(BaseModel):
    kind: StepKind
    text: str
    source: Source | None
    refused_by: Literal["gateway"] | None


class Failure(BaseModel):
    reason: Annotated[str, Field(min_length=1)]
