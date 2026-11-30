"""The shapes of what the improver reads. From the held-out set it holds scores
only."""

from pydantic import BaseModel

from backend.allowed_models import AllowedModel
from backend.models import Money, Verdict
from backend.platform_settings import Dollars, Floors, Margins
from backend.run_models import ClaimGrade, Cost, Scores
from backend.version_models import Configuration


class AgentsView(BaseModel):
    """The claim agent's answer, empty for a claim it didn't decide."""

    decision: Verdict | None
    payout: Money | None
    rationale: str | None
    section: str | None


class HandlersView(BaseModel):
    decision: Verdict
    payout: Money
    reason: str
    reference: str


class Reviewed(BaseModel):
    """A claim of the evaluation set: both answers, and the judge's."""

    claim_id: str
    summary: str
    agent: AgentsView
    handler: HandlersView
    judge: ClaimGrade | None


class EvaluationSet(BaseModel):
    wrong: list[Reviewed]
    explained_least_well: list[Reviewed]


class EarlierRound(BaseModel):
    recipe_version: int
    version: int | None
    model: str | None
    effort: str | None
    reason: str | None
    kept: bool | None
    why: str | None
    held_out_before: Scores | None
    held_out_after: Scores | None
    rejections: list[str]
    ending: str | None


class Results(BaseModel):
    current_version: Configuration
    evaluation_scores: Scores | None
    held_out_scores: Scores | None
    evaluation_set: EvaluationSet
    earlier_rounds: list[EarlierRound]
    objectives_on_the_held_out_set: Floors
    noise: Margins
    tolerance: Margins
    rule: str
    spending_limit: Dollars
    left_to_spend: Cost
    models_allowed: list[AllowedModel]
