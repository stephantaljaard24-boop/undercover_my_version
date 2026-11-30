"""The shapes of the configuration's versions, the recipe's and their diffs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from backend.run_models import Scores

# The parts of the configuration that a version can change.
Part = Literal["instructions", "model", "effort"]
PARTS: tuple[Part, ...] = ("instructions", "model", "effort")
Standing = Literal["current", "kept", "rolled_back", "under_test"]
Change = Literal["added", "removed", "same"]


class Configuration(BaseModel):
    """What the claim agent works with: a version's instructions, model and effort."""

    version: int
    instructions: str
    model: str
    effort: str


class Origin(BaseModel):
    """Why a version was made, from which one, and by whom."""

    reason: str
    proposed_by: str | None
    approved_by: str | None
    created_at: datetime
    based_on: int | None


class Version(Configuration, Origin):
    # Whether the rule kept it. None until it has a verdict.
    kept: bool | None


class VersionView(Configuration, Origin):
    standing: Standing
    changed: list[Part]
    # The average over the held-out evaluations rounds ran on it, if any.
    held_out: Scores | None


class Recipe(Origin):
    version: int
    text: str


class DiffLine(BaseModel):
    change: Change
    text: str


class VersionDiff(BaseModel):
    """What a version changed from the one it was proposed from."""

    version: int
    based_on: int | None
    model_before: str
    model_after: str
    effort_before: str
    effort_after: str
    lines: list[DiffLine]


class RecipeDiff(BaseModel):
    version: int
    based_on: int | None
    lines: list[DiffLine]
