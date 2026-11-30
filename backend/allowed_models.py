"""The models the claim agent may use, with their reasoning efforts and prices."""

import os
from decimal import Decimal

from pydantic import BaseModel

from backend.data import load_json
from backend.platform_settings import Number

# The effort of a model that none is set for, as `none` is a level some models have.
DEFAULT_EFFORT = "default"


class AllowedModel(BaseModel):
    model: str
    efforts: list[str]
    # Dollars per million tokens.
    input_price: Number
    output_price: Number


def allowed() -> list[AllowedModel]:
    """The models in data/models.json, or only MODEL_NAME's when that is set, which
    is a free model with no effort to choose."""
    if name := os.getenv("MODEL_NAME"):
        free = Decimal(0)
        return [
            AllowedModel(
                model=name,
                efforts=[DEFAULT_EFFORT],
                input_price=free,
                output_price=free,
            )
        ]
    return [AllowedModel(**model) for model in load_json("models.json")]
