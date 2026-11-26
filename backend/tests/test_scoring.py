"""Scoring one answer against a handler's, with made-up amounts."""

from decimal import Decimal

import pytest

from backend.scoring import Answer, answer_of, is_right, mistake_cost


def approve(payout):
    return Answer("approve", Decimal(payout))


DECLINE = Answer("decline", Decimal(0))
REFER = Answer("refer", Decimal(0))


@pytest.mark.parametrize(
    ("answer", "expected", "right", "cost"),
    [
        (approve("100.00"), approve("100.00"), True, "0.00"),
        (approve("101.00"), approve("100.00"), True, "1.00"),
        (approve("99.00"), approve("100.00"), True, "1.00"),
        (approve("101.01"), approve("100.00"), False, "1.01"),
        (approve("98.99"), approve("100.00"), False, "1.01"),
        (DECLINE, approve("100.00"), False, "1500"),
        (DECLINE, REFER, False, "1500"),
        (approve("300.00"), DECLINE, False, "300.00"),
        (approve("300.00"), REFER, False, "300.00"),
        (REFER, approve("100.00"), False, "50"),
        (REFER, DECLINE, False, "50"),
        (REFER, REFER, True, "0"),
        (DECLINE, DECLINE, True, "0"),
    ],
)
def test_an_answer_against_the_handlers(answer, expected, right, cost):
    assert is_right(answer, expected) is right
    assert mistake_cost(answer, expected) == Decimal(cost)


def test_a_claim_with_no_decision_counts_as_a_referral():
    assert answer_of(None, None) == REFER
    assert answer_of("approve", Decimal("12.50")) == approve("12.50")
