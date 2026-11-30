"""Scoring the agent's answers against the handlers', as our labs do."""

from decimal import Decimal
from typing import NamedTuple

from backend.models import Verdict
from backend.run_models import EvaluationClaim, Measures, Scores
from backend.summary import total_cost, total_milliseconds

WRONGFUL_DECLINE = Decimal(1500)
NEEDLESS_REFERRAL = Decimal(50)
# A payout this close to the handler's is right.
CLOSE_ENOUGH = Decimal(1)


class Answer(NamedTuple):
    decision: Verdict
    payout: Decimal


def answer_of(decision: Verdict | None, payout: Decimal | None) -> Answer:
    """The agent's answer. A claim it didn't decide counts as a referral."""
    if decision is None or payout is None:
        return Answer("refer", Decimal(0))
    return Answer(decision, payout)


def is_right(answer: Answer, expected: Answer) -> bool:
    """True when the decision matches and the payout is within a dollar."""
    close = abs(answer.payout - expected.payout) <= CLOSE_ENOUGH
    return answer.decision == expected.decision and close


def mistake_cost(answer: Answer, expected: Answer) -> Decimal:
    """What the answer costs UnderCover, against the handler's."""
    if answer.decision == expected.decision:
        # Only an approval pays, so only its amount can be wrong.
        return abs(answer.payout - expected.payout)
    if answer.decision == "decline":
        return WRONGFUL_DECLINE
    if answer.decision == "approve":
        return answer.payout
    return NEEDLESS_REFERRAL


def measures(claims: list[EvaluationClaim], run_milliseconds: int | None) -> Measures:
    """The measures of an evaluation over all its claims."""
    pairs = [
        (
            answer_of(claim.decision, claim.payout),
            Answer(claim.handler_decision, claim.handler_payout),
        )
        for claim in claims
    ]
    count = len(pairs)

    def share(matching: int) -> Decimal:
        return Decimal(matching) / count

    graded = [claim.grade.grade for claim in claims if claim.grade]
    return Measures(
        decision_accuracy=share(sum(a.decision == e.decision for a, e in pairs)),
        accuracy=share(sum(is_right(a, e) for a, e in pairs)),
        cost_of_mistakes=sum((mistake_cost(a, e) for a, e in pairs), Decimal(0)),
        straight_through=share(sum(a.decision != "refer" for a, _ in pairs)),
        cost_per_claim=total_cost(claims) / count,
        milliseconds_per_claim=round(total_milliseconds(claims) / count),
        run_milliseconds=run_milliseconds,
        grade=sum(graded, Decimal(0)) / len(graded) if graded else None,
    )


def mean(values: list[Decimal]) -> Decimal:
    return sum(values, Decimal(0)) / len(values)


def average(measured: list[Measures]) -> Scores | None:
    """A version's average scores over some evaluations, or None for none. The
    grade is the average over those that have one."""
    if not measured:
        return None
    graded = [m.grade for m in measured if m.grade is not None]
    seconds = [Decimal(m.milliseconds_per_claim) / 1000 for m in measured]
    return Scores(
        runs=len(measured),
        accuracy=mean([m.accuracy for m in measured]),
        grade=mean(graded) if graded else None,
        cost_per_claim=mean([m.cost_per_claim for m in measured]),
        seconds_per_claim=mean(seconds),
    )
