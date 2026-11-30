"""The rule that keeps or rolls back a version, with measures worked out by hand."""

from decimal import Decimal

import pytest

from backend import platform_settings, verdict
from backend.round_models import RoundSettings
from backend.run_models import Scores

STARTING = platform_settings.starting()
SETTINGS = RoundSettings(**STARTING.model_dump(include=set(RoundSettings.model_fields)))


def scores(accuracy, grade, cost, seconds) -> Scores:
    return Scores(
        runs=2,
        accuracy=Decimal(accuracy),
        grade=None if grade is None else Decimal(grade),
        cost_per_claim=Decimal(cost),
        seconds_per_claim=Decimal(seconds),
    )


# The current version: 64% accuracy, grade 1.20, $0.0020 and 60 s a claim.
CURRENT = scores("0.64", "1.20", "0.0020", "60")


def judged(new: Scores, old: Scores = CURRENT) -> tuple[bool, str]:
    return verdict.keep_or_roll_back(new, old, SETTINGS)


def test_new_a_is_kept():
    # Accuracy 0.80 is over 0.64 + 0.10. Cost is up 50% (tolerance 100%) and time
    # 17% (tolerance 25%).
    kept, why = judged(scores("0.80", "1.30", "0.0030", "70"))
    assert (kept, why) == (True, "Accuracy improved.")


def test_new_b_is_rolled_back_for_its_time():
    # 76 s is over 60 s x 1.25 = 75 s.
    kept, why = judged(scores("0.80", "1.30", "0.0030", "76"))
    assert (kept, why) == (False, "Time per claim got worse.")


def test_a_score_must_pass_the_line_not_touch_it():
    # Accuracy up exactly the noise, time up exactly the tolerance, cost doubled.
    on_the_lines = scores("0.74", "1.20", "0.0040", "75")
    assert judged(on_the_lines) == (
        False,
        "No measure improved by more than the noise.",
    )
    assert judged(scores("0.7401", "1.20", "0.0040", "75"))[0] is True


@pytest.mark.parametrize(("cost", "kept"), [("0.001699", True), ("0.0017", False)])
def test_cost_improves_as_a_fraction_of_the_old_value(cost, kept):
    # 15% less than $0.0020 is $0.0017, which has to be passed.
    assert judged(scores("0.64", "1.20", cost, "60"))[0] is kept


@pytest.mark.parametrize(
    ("new", "why"),
    [
        (scores("0.80", None, "0.0020", "60"), "It has no grade."),
        (
            scores("0.59", "1.30", "0.0010", "30"),
            "It missed the objectives on accuracy.",
        ),
        (
            scores("0.80", "0.99", "0.0010", "30"),
            "It missed the objectives on the judge's grade.",
        ),
        (
            scores("0.80", "1.04", "0.0020", "60"),
            "The judge's grade got worse.",
        ),
        (
            scores("0.80", "1.30", "0.0041", "60"),
            "Cost per claim got worse.",
        ),
    ],
)
def test_a_version_is_rolled_back(new, why):
    assert judged(new) == (False, why)


def test_a_current_version_without_a_grade_leaves_the_grade_out():
    ungraded = scores("0.64", None, "0.0020", "60")
    assert judged(scores("0.80", "1.00", "0.0020", "60"), ungraded) == (
        True,
        "Accuracy improved.",
    )
    assert judged(scores("0.80", "0.90", "0.0020", "60"), ungraded)[0] is False
