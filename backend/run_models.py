"""The shapes of runs: what the agent records about its work, and how it adds up."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PlainSerializer

from backend.models import Money, Status, Verdict

# The most claim agents that may work at once.
MAX_AGENTS = 25
MICRODOLLAR = Decimal("0.000001")

Count = Annotated[int, Field(ge=0)]
Agents = Annotated[int, Field(ge=1, le=MAX_AGENTS)]
# A model cost in dollars, kept exact and sent to six places.
Cost = Annotated[
    Decimal,
    PlainSerializer(lambda d: str(d.quantize(MICRODOLLAR)), return_type=str),
]
RunKind = Literal["dispatch", "evaluation"]
RunStatus = Literal["running", "finished", "stopped"]


class ModelCall(BaseModel):
    """What one model call on a claim used, and the run it was made in, if any."""

    run_id: str | None
    input_tokens: Count
    output_tokens: Count
    cost: Annotated[Decimal, Field(ge=0)]


class WorkTime(BaseModel):
    """One stretch of work on a claim, and the run it happened in, if any."""

    run_id: str | None
    milliseconds: Count


class DispatchStart(BaseModel):
    """What a handler starts a dispatch with."""

    agents: Agents


class NewDispatch(BaseModel):
    """What a dispatch is started with: claim agents at once, model and effort."""

    agents: Agents
    model: Annotated[str, Field(min_length=1)]
    effort: Annotated[str, Field(min_length=1)]


class RunClaims(BaseModel):
    claim_ids: list[str]


class Run(BaseModel):
    run_id: str
    kind: RunKind
    status: RunStatus
    agents: int
    model: str
    effort: str
    started_at: datetime
    finished_at: datetime | None


class RunClaim(BaseModel):
    """One claim of a run: where it stands now, and what the run spent on it."""

    claim_id: str
    status: Status
    decision: Verdict | None
    payout: Money | None
    started_at: datetime | None
    cost: Cost
    milliseconds: int


class HeldPayout(BaseModel):
    claim_id: str
    payout: Money


class Summary(BaseModel):
    """How a dispatch's claims stood when it finished."""

    approved: int
    declined: int
    referred: int
    awaiting_sign_off: list[HeldPayout]
    needs_handler: list[str]
    in_progress: list[str]
    waiting: list[str]


class Dispatch(Run):
    """A dispatch with its claims, its totals and, once finished, its summary."""

    claims: list[RunClaim]
    cost: Cost
    milliseconds: int
    run_milliseconds: int | None
    summary: Summary | None
