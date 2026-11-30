"""What a round has left of its spending limit, and what an evaluation is likely
to cost."""

from decimal import Decimal

from backend.allowed_models import AllowedModel


def left(limit: Decimal, spent: Decimal) -> Decimal:
    return max(limit - spent, Decimal(0))


def spent_out(limit: Decimal, spent: Decimal) -> bool:
    """True once nothing is left, after which no new claim or model call starts."""
    return spent >= limit


def price_ratio(new: AllowedModel, current: AllowedModel) -> Decimal:
    """The larger of the ratios of two models' input and output prices."""
    pairs = (
        (new.input_price, current.input_price),
        (new.output_price, current.output_price),
    )
    # A model with no price can't be scaled from, so it counts as the same.
    return max(a / b if b else Decimal(1) for a, b in pairs)


def cost_per_claim(
    model: str,
    current_model: str,
    highest: dict[str, Decimal],
    prices: dict[str, AllowedModel],
) -> Decimal | None:
    """What a claim is likely to cost on a model: the highest cost per claim seen
    for it, or for a model with no runs, the current model's scaled by price.
    None when there is nothing to go by."""
    if model in highest:
        return highest[model]
    if current_model not in highest or model not in prices:
        return None
    if current_model not in prices:
        return highest[current_model]
    return highest[current_model] * price_ratio(prices[model], prices[current_model])
