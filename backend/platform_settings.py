"""The platform's settings, their limits and their starting values."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, PlainSerializer

from backend.data import load_json
from backend.models import Money
from backend.run_models import Agents

# A number sent as it is, such as "0.15" or "1".
Number = Annotated[
    Decimal,
    PlainSerializer(lambda d: format(d.normalize(), "f"), return_type=str),
]
# A share of claims, or a difference between two shares.
SharePoints = Annotated[Number, Field(ge=0, le=1)]
# The judge's grade, from 0 for F to 3 for A, or a difference between two grades.
GradePoints = Annotated[Number, Field(ge=0, le=3)]
# A change as a fraction of the old value, so 1 means double.
Fraction = Annotated[Number, Field(ge=0, le=10)]
Dollars = Annotated[Money, Field(decimal_places=2)]


class Floors(BaseModel):
    """The business objectives, which a version's held-out scores must meet."""

    accuracy: SharePoints
    grade: GradePoints


class Margins(BaseModel):
    """How far each measure may move: the noise, or the tolerance."""

    accuracy: SharePoints
    grade: GradePoints
    cost_per_claim: Fraction
    seconds_per_claim: Fraction


class Settings(BaseModel):
    """Every setting a handler can change."""

    approval_limit: Annotated[Dollars, Field(ge=0, le=1_000_000)]
    floors: Floors
    noise: Margins
    tolerance: Margins
    # What a round of improvement may spend, in dollars.
    round_limit: Annotated[Dollars, Field(gt=0, le=100)]
    # The claim agents at once in the improver's evaluations.
    agents: Agents


def starting() -> Settings:
    """The settings a new database starts with."""
    limit = load_json("company.json")["payout_approval_limit"]
    return Settings(approval_limit=limit, **load_json("settings.json"))
