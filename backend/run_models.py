"""The shapes of runs: what the agent records about its work, and how it adds up."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, PlainSerializer

from backend.models import Money, Status, Verdict

# The most claim agents that may work at once.
MAX_AGENTS = 25
MICRODOLLAR = Decimal("0.000001")
TEN_THOUSANDTH = Decimal("0.0001")
HUNDREDTH = Decimal("0.01")
TENTH = Decimal("0.1")

Count = Annotated[int, Field(ge=0)]
Agents = Annotated[int, Field(ge=1, le=MAX_AGENTS)]
# A model cost in dollars, kept exact and sent to six places.
Cost = Annotated[
    Decimal,
    PlainSerializer(lambda d: str(d.quantize(MICRODOLLAR)), return_type=str),
]
# A share of an evaluation's claims, from 0 to 1, sent to four places.
Share = Annotated[
    Decimal,
    PlainSerializer(lambda d: str(d.quantize(TEN_THOUSANDTH)), return_type=str),
]
# A grade from the judge, or an average of grades, sent to two places.
Score = Annotated[
    Decimal,
    PlainSerializer(lambda d: str(d.quantize(HUNDREDTH)), return_type=str),
]
# Seconds, sent to one place.
Seconds = Annotated[
    Decimal,
    PlainSerializer(lambda d: str(d.quantize(TENTH)), return_type=str),
]
# The labelled sets an evaluation can copy.
SetName = Literal["evaluation", "held_out"]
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
    """What a dispatch is started with: claim agents at once, the configuration's
    version, and the model and effort used."""

    agents: Agents
    version: Annotated[int, Field(ge=1)]
    model: Annotated[str, Field(min_length=1)]
    effort: Annotated[str, Field(min_length=1)]


class EvaluationStart(DispatchStart):
    """What a handler starts an evaluation with: a set, whole or tiny, and N."""

    set_name: SetName
    tiny: bool


class NewEvaluation(NewDispatch):
    """What an evaluation is recorded with: its set, and its round if any."""

    set_name: SetName
    tiny: bool
    round_id: str | None


class RunClaims(BaseModel):
    claim_ids: list[str]


class Run(BaseModel):
    run_id: str
    kind: RunKind
    status: RunStatus
    agents: int
    model: str
    effort: str
    version: int
    started_at: datetime
    finished_at: datetime | None


class NewEvaluationRun(Run):
    """A new evaluation, with the copies it is to work."""

    claim_ids: list[str]


class EvaluationRun(Run):
    set_name: SetName
    tiny: bool
    round_id: str | None


class HandlerDecision(BaseModel):
    """The handlers' decision on a claim of a labelled set, with why."""

    claim_id: str
    decision: Verdict
    payout: Decimal
    reason: str
    reference: str


class Copy(BaseModel):
    """A claim copied for an evaluation: its new id, record and original."""

    claim_id: str
    original_id: str
    data: str


class CopyNote(BaseModel):
    """Which claim a copy was made from, and what the agent decided and why."""

    claim_id: str
    original_id: str
    decision: Verdict | None
    explanation: str | None
    policy_section: str | None


class ClaimGrade(BaseModel):
    """The judge's grade of a claim's explanation."""

    letter: Literal["F", "C", "B", "A"]
    # From 0 for F to 3 for A.
    grade: Score
    # Whether the agent gave the same grounds and the same section: yes from 0.5.
    same_grounds: bool
    same_section: bool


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


class Measures(BaseModel):
    """How an evaluation did: its answers, its cost and its time."""

    decision_accuracy: Share
    accuracy: Share
    cost_of_mistakes: Money
    straight_through: Share
    cost_per_claim: Cost
    milliseconds_per_claim: int
    run_milliseconds: int | None
    # The average over the claims the judge graded, or None when it graded none.
    grade: Score | None


class Scores(BaseModel):
    """A version's average scores on a set, over whole-set evaluations that rounds
    ran. It has no grade when none of them has one."""

    runs: int
    accuracy: Share
    grade: Score | None
    cost_per_claim: Cost
    seconds_per_claim: Seconds


class EvaluationClaim(RunClaim):
    """A copy's answer beside the handlers' decision on its original."""

    original_id: str
    explanation: str | None
    handler_decision: Verdict
    handler_payout: Money
    # True when the answer is not right. None while there is no answer yet.
    miss: bool | None
    grade: ClaimGrade | None


class Evaluation(EvaluationRun):
    """An evaluation, with its measures once it has ended."""

    claim_count: int
    measures: Measures | None
    # What the judge cost, kept apart from the claim agent's cost.
    judge_cost: Cost


class EvaluationDetail(Evaluation):
    claims: list[EvaluationClaim]


class EvaluationRef(BaseModel):
    run_id: str
