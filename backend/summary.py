"""What a run's claims add up to, from where they stand and what was spent."""

from collections import Counter
from collections.abc import Sequence
from decimal import Decimal

from backend.run_models import HeldPayout, RunClaim, Summary


def total_cost(claims: Sequence[RunClaim]) -> Decimal:
    return sum((claim.cost for claim in claims), Decimal(0))


def total_milliseconds(claims: Sequence[RunClaim]) -> int:
    return sum(claim.milliseconds for claim in claims)


def summarize(claims: list[RunClaim]) -> Summary:
    """Count the decisions, and list what still needs someone."""
    decisions = Counter(claim.decision for claim in claims)

    def standing(status: str) -> list[str]:
        return [claim.claim_id for claim in claims if claim.status == status]

    return Summary(
        approved=decisions["approve"],
        declined=decisions["decline"],
        referred=decisions["refer"],
        awaiting_sign_off=[
            HeldPayout(claim_id=claim.claim_id, payout=claim.payout)
            for claim in claims
            if claim.status == "awaiting_sign_off" and claim.payout is not None
        ],
        needs_handler=standing("needs_handler"),
        in_progress=standing("in_progress"),
        waiting=standing("waiting"),
    )
