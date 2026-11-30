"""The typed answers the backend gives the improver, and what it records."""

from decimal import Decimal

from pydantic import BaseModel, Field

from agent.undercover.records import Configuration


class AllowedModel(BaseModel):
    model: str
    efforts: list[str]


class RoundState(BaseModel):
    """A round of improvement as it stands."""

    round_id: str
    stage: str
    recipe: str
    agents: int
    base_version: int
    tried_version: int | None
    judged: bool
    new_recipe: int | None
    # The kinds of proposal the round still takes: "change" and "recipe".
    may_propose: list[str]
    spent: Decimal
    limit: Decimal
    models: list[AllowedModel]

    def allows(self, model: str, effort: str) -> bool:
        return any(m.model == model and effort in m.efforts for m in self.models)

    @property
    def stopped(self) -> bool:
        return self.stage in ("stopped", "finished")

    @property
    def spent_out(self) -> bool:
        return self.spent >= self.limit


class ProposedChange(BaseModel):
    """A new version of the claim agent's configuration, and why."""

    instructions: str = Field(min_length=1)
    model: str = Field(min_length=1)
    effort: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class ProposedRecipe(BaseModel):
    recipe: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class Plan(BaseModel):
    """The evaluations to run next, and the configuration they test."""

    configuration: Configuration
    sets: list[str]


class Scores(BaseModel):
    """A version's average scores on a set, as the backend writes them."""

    runs: int
    accuracy: str
    grade: str | None
    cost_per_claim: str
    seconds_per_claim: str


class Verdict(BaseModel):
    kept: bool
    why: str
    held_out_before: Scores | None
    held_out_after: Scores | None
    evaluation_after: Scores | None


class Saved(BaseModel):
    """The number of a version, or of a recipe, that has just been saved."""

    version: int
