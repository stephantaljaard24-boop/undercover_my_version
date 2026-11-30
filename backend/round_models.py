"""The shapes of a round of improvement: its record, its proposals and what the
agent's service records about it."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, Field, model_validator

from backend.allowed_models import AllowedModel
from backend.platform_settings import Dollars, Floors, Margins
from backend.run_models import Agents, Cost, Count, RunStatus, Scores, SetName
from backend.version_models import Configuration, DiffLine

Stage = Literal[
    "first_evaluations",
    "improving",
    "change_waiting",
    "evaluating",
    "verdict",
    "recipe_waiting",
    "finished",
    "stopped",
]
ProposalKind = Literal["change", "recipe"]
# The evaluations a round runs: the current version's missing ones, or the new one's.
Purpose = Literal["first", "version"]
Text = Annotated[str, Field(min_length=1)]


class RoundSettings(BaseModel):
    """The improvement settings a round works to, as they stood when it started."""

    floors: Floors
    noise: Margins
    tolerance: Margins
    round_limit: Dollars
    agents: Agents


class OpeningRound(BaseModel):
    """What a new round starts from: who started it, and the recipe, the version
    and the settings it works to."""

    round_id: str
    started_by: str
    recipe_version: int
    base_version: int
    settings: RoundSettings


class Round(OpeningRound):
    stage: Stage
    started_at: datetime
    finished_at: datetime | None
    # The version made from the approved change, once there is one.
    tried_version: int | None
    # The verdict on that version, and why.
    kept: bool | None
    why: str | None
    before: Scores | None
    after: Scores | None
    new_recipe: int | None
    # Why the round finished or stopped.
    ending: str | None


class Proposal(BaseModel):
    """What the improver proposed, and what a handler decided about it."""

    number: int
    kind: ProposalKind
    reason: str
    # A change has instructions, a model and an effort; a new recipe has its text.
    instructions: str | None
    model: str | None
    effort: str | None
    recipe: str | None
    based_on: int
    proposed_at: datetime
    approved: bool | None
    decided_by: str | None
    decided_at: datetime | None
    rejection: str | None
    # The version of the configuration or recipe saved from it.
    saved: int | None


class ProposalView(Proposal):
    """A proposal with what it changes from the version it was made from."""

    lines: list[DiffLine]
    model_before: str | None
    effort_before: str | None


class RoundEvaluation(BaseModel):
    run_id: str
    version: int
    set_name: SetName
    status: RunStatus


class RoundView(Round):
    """A round as the dashboard shows it."""

    cost: Cost
    # How many of the three evaluations of the stage under way have started.
    progress: int
    evaluations: list[RoundEvaluation]
    proposals: list[ProposalView]


class RoundState(BaseModel):
    """A round as the agent's service needs it."""

    round_id: str
    stage: Stage
    recipe: str
    agents: int
    base_version: int
    tried_version: int | None
    judged: bool
    new_recipe: int | None
    # The kinds of proposal the round still takes.
    may_propose: list[ProposalKind]
    spent: Cost
    limit: Dollars
    models: list[AllowedModel]


class RoundStart(BaseModel):
    """Who starts a round."""

    handler: Text


class RoundStarted(BaseModel):
    round_id: str


class StageChange(BaseModel):
    stage: Literal["improving"]


class PlanRequest(BaseModel):
    purpose: Purpose


class Plan(BaseModel):
    """The evaluations to run next, and the configuration they test."""

    configuration: Configuration
    sets: list[SetName]


class NewChange(BaseModel):
    instructions: Text
    model: Text
    effort: Text
    reason: Text


class NewRecipe(BaseModel):
    recipe: Text
    reason: Text


class ProposalRef(BaseModel):
    number: int


class Rejection(BaseModel):
    """Why a handler turns a proposal down, which the improver is told."""

    reason: Text


class ProposalDecision(BaseModel):
    """A handler's decision on a proposal, as the agent's service records it."""

    approved: bool
    handler: Text
    # Empty for an approval.
    reason: str

    @model_validator(mode="after")
    def check_reason(self) -> Self:
        if not self.approved and not self.reason.strip():
            raise ValueError("A rejection needs a reason")
        return self


class ModelUse(BaseModel):
    """What one of the improver's model calls used."""

    input_tokens: Count
    output_tokens: Count
    cost: Annotated[Decimal, Field(ge=0)]


class Ending(BaseModel):
    reason: Text


class Judged(BaseModel):
    """Whether the tried version was kept, why, and the held-out scores compared."""

    kept: bool
    why: str
    held_out_before: Scores | None
    held_out_after: Scores | None


class Verdict(Judged):
    """A verdict with the new version's scores on the evaluation set too."""

    evaluation_after: Scores | None
