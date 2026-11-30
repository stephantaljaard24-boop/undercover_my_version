"""The rule that keeps a new version or rolls it back, from its held-out scores and
the current version's. It is our labs' rule, with the business's settings."""

from backend.round_models import RoundSettings
from backend.run_models import Scores

NAMES = {
    "accuracy": "accuracy",
    "grade": "the judge's grade",
    "cost_per_claim": "cost per claim",
    "seconds_per_claim": "time per claim",
}
RULE = (
    "A new version is kept when it meets the objectives on its held-out scores, at "
    "least one measure improves by more than its noise and none gets worse by more "
    "than its tolerance. Accuracy and the grade are compared as differences, cost "
    "and time as fractions of the old value. A version without a grade is rolled "
    "back."
)


def compare(
    new: Scores, old: Scores, settings: RoundSettings
) -> tuple[list[str], list[str]]:
    """The measures that improved by more than the noise, and those that got worse
    by more than the tolerance. A grade the old version lacks counts as neither."""
    noise, tolerance = settings.noise, settings.tolerance
    better, worse = [], []
    higher = [("accuracy", new.accuracy, old.accuracy)]
    if new.grade is not None and old.grade is not None:
        higher.append(("grade", new.grade, old.grade))
    for name, now, before in higher:
        if now > before + getattr(noise, name):
            better.append(name)
        if now < before - getattr(tolerance, name):
            worse.append(name)
    lower = [
        ("cost_per_claim", new.cost_per_claim, old.cost_per_claim),
        ("seconds_per_claim", new.seconds_per_claim, old.seconds_per_claim),
    ]
    for name, now, before in lower:
        if now < before * (1 - getattr(noise, name)):
            better.append(name)
        if now > before * (1 + getattr(tolerance, name)):
            worse.append(name)
    return better, worse


def named(measures: list[str]) -> str:
    return " and ".join(NAMES[measure] for measure in measures)


def capitalized(text: str) -> str:
    return text[0].upper() + text[1:] + "."


def keep_or_roll_back(
    new: Scores, old: Scores, settings: RoundSettings
) -> tuple[bool, str]:
    """Whether to keep a new version, and why."""
    if new.grade is None:
        return False, "It has no grade."
    floors = settings.floors
    missed = [
        name
        for name, score in (("accuracy", new.accuracy), ("grade", new.grade))
        if score < getattr(floors, name)
    ]
    if missed:
        return False, f"It missed the objectives on {named(missed)}."
    better, worse = compare(new, old, settings)
    if worse:
        return False, capitalized(f"{named(worse)} got worse")
    if not better:
        return False, "No measure improved by more than the noise."
    return True, capitalized(f"{named(better)} improved")
