"""The shapes of what the agent records about its work."""

from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field

Count = Annotated[int, Field(ge=0)]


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
