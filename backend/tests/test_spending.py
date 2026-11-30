"""What an evaluation is likely to cost, worked out by hand."""

from decimal import Decimal

from backend import allowed_models, spending

PRICES = {model.model: model for model in allowed_models.allowed()}
LUNA = "openai/gpt-6-luna"
GEMINI = "google/gemini-3.5-flash-lite"
SEEN = {LUNA: Decimal("0.002")}


def per_claim(model, highest=SEEN):
    return spending.cost_per_claim(model, LUNA, highest, PRICES)


def test_a_model_with_runs_costs_its_highest_seen():
    assert per_claim(LUNA) == Decimal("0.002")


def test_a_model_with_no_runs_is_scaled_by_the_larger_price_ratio():
    # Gemini is 3 times Luna's price in and 5 times out, so 5 x $0.002.
    assert per_claim(GEMINI) == Decimal("0.010")


def test_nothing_to_go_by_gives_no_estimate():
    assert per_claim(LUNA, {}) is None
    assert per_claim(GEMINI, {}) is None


def test_what_is_left_and_spent_out():
    limit = Decimal("0.50")
    assert spending.left(limit, Decimal("0.40")) == Decimal("0.10")
    assert spending.left(limit, Decimal("0.60")) == 0
    assert spending.spent_out(limit, Decimal("0.50"))
    assert not spending.spent_out(limit, Decimal("0.499999"))
