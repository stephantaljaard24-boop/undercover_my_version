"""Helpers for tests that record a decision, which an approval can't be without a
calculation on file for the claim's attempt."""

from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException

from backend import db
from backend.models import CENT, CalcStep, Calculation
from backend.store import calculations, claims

MAKER = "UnderCover Agent, version 1"


def put_calculation(claim_id: str, payout: str) -> None:
    """Write the claim's calculation of a payout straight into the store. A claim
    that is unknown, or hasn't started and so has no attempt, gets nothing."""
    amount = Decimal(payout).quantize(CENT, rounding=ROUND_HALF_UP)
    calculation = Calculation(
        lines=[CalcStep(step="Expenses", amount=amount)], payout=amount
    )
    with db.engine().connect() as conn:
        try:
            thread_id = claims.claim_row(conn, claim_id)["thread_id"]
        except HTTPException:
            return
        if thread_id:
            calculations.save(conn, claim_id, thread_id, calculation)
