"""The rules for moving claims and runs along: statuses, attempts, sign-off and
payment, who may do what, and where a version stands."""

import json
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException

from backend.allowed_models import AllowedModel
from backend.models import ClaimDetail, Decision, Handler, Status
from backend.run_models import Copy, Run, RunKind
from backend.version_models import PARTS, Part, Standing, Version

MAX_ATTEMPTS = 2
# The judge's checks are shown as yes from this probability.
YES_FROM = Decimal("0.5")


def require_status(claim_id: str, status: str, expected: Status) -> None:
    """Raise a 409 unless the claim has the status the move needs."""
    if status != expected:
        raise HTTPException(409, f"Claim {claim_id} is {status}, not {expected}")


def new_thread_id(claim_id: str) -> str:
    """Name a new thread of work on a claim."""
    return f"{claim_id}-{uuid4().hex[:8]}"


def copy_of(original_id: str, data: str) -> Copy:
    """A copy of a claim for an evaluation, with an id that says nothing of the
    original, written into its record too."""
    claim_id = f"CLM-{uuid4().hex[:8]}"
    record = {**json.loads(data), "claim_id": claim_id}
    return Copy(claim_id=claim_id, original_id=original_id, data=json.dumps(record))


def require_queue_claim(claim_id: str, evaluation_id: str | None) -> None:
    """Raise a 409 for an evaluation's copy, which nobody signs off."""
    if evaluation_id is not None:
        raise HTTPException(
            409, f"Claim {claim_id} is an evaluation's copy, which nobody signs off"
        )


def new_id(kind: RunKind | Literal["round"]) -> str:
    """Name a new run or round, so that its id also tags its traces."""
    return f"{kind}-{uuid4().hex[:8]}"


def require_running(run: Run) -> None:
    """Raise a 409 unless the run is running: an ended run stays as it was."""
    if run.status != "running":
        raise HTTPException(409, f"Run {run.run_id} is {run.status}, not running")


def run_milliseconds(run: Run) -> int | None:
    """How long a run took from start to finish, if it finished."""
    if run.finished_at is None:
        return None
    return round((run.finished_at - run.started_at).total_seconds() * 1000)


def status_after_decision(decision: Decision, limit: Decimal) -> Status:
    """A decline or referral is decided. An approval is paid first, and a payout
    over the approval limit waits for sign-off before that."""
    if decision.decision != "approve":
        return "decided"
    return "awaiting_sign_off" if decision.payout > limit else "in_progress"


def require_holdable(claim: ClaimDetail) -> None:
    """Raise a 409 unless the claim is an approved, unpaid one in progress."""
    require_status(claim.claim_id, claim.status, "in_progress")
    if claim.decision is None or claim.decision.decision != "approve":
        raise HTTPException(409, f"Claim {claim.claim_id} has no approved payout")


def status_after_failure(attempts: int) -> Status:
    """A claim goes back to waiting, until it has failed too often."""
    return "needs_handler" if attempts >= MAX_ATTEMPTS else "waiting"


def is_repeat_decision(claim: ClaimDetail, decision: Decision) -> bool:
    """True if the claim already has this decision. A different one is a 409."""
    existing = claim.decision
    if existing is None:
        return False
    if (existing.decision, existing.payout) != (decision.decision, decision.payout):
        raise HTTPException(
            409, f"Claim {claim.claim_id} already has a {existing.decision} decision"
        )
    return True


def require_undecided(claim: ClaimDetail) -> None:
    """Raise a 409 for a claim with a decision, which never goes back in the queue."""
    if claim.decision is not None:
        raise HTTPException(
            409, f"Claim {claim.claim_id} has a decision and can't go back in the queue"
        )


def require_within_limit(amount: Decimal, limit: Decimal) -> None:
    """Raise a 403 for a payment over the approval limit, whatever the claim."""
    if amount > limit:
        raise HTTPException(
            403, f"A payment over ${limit:,.2f} needs a handler's sign-off."
        )


def payment_is_due(claim: ClaimDetail, amount: Decimal) -> bool:
    """True if the payment is to be made, and False if it is a repeat.

    Raise unless the amount is the approved payout and the payout is allowed.
    """
    decision = claim.decision
    if decision is None or decision.decision != "approve":
        raise HTTPException(409, f"Claim {claim.claim_id} has no approved payout")
    # The limit the decision was recorded under, so that changing it later
    # neither frees a held payout nor holds one that was free.
    limit = decision.approval_limit
    if decision.payout > limit and claim.sign_off is None:
        raise HTTPException(
            403, f"A payout over ${limit:,.2f} needs a handler's sign-off."
        )
    if amount != decision.payout:
        raise HTTPException(409, f"The payout is ${decision.payout:,.2f}")
    return claim.payment is None


def standing(version: Version, current: int) -> Standing:
    if version.version == current:
        return "current"
    if version.kept is None:
        return "under_test"
    return "kept" if version.kept else "rolled_back"


def changed_parts(version: Version, base: Version | None) -> list[Part]:
    """What a version changed from the one it was made from."""
    if base is None:
        return []
    return [p for p in PARTS if getattr(version, p) != getattr(base, p)]


def require_allowed(model: str, effort: str, allowed: list[AllowedModel]) -> None:
    """Raise a 409 for a model and effort that are not among those allowed."""
    if not any(m.model == model and effort in m.efforts for m in allowed):
        raise HTTPException(409, f"{model} at effort {effort} isn't allowed")


def require_handler(handler: Handler | None, email: str) -> Handler:
    """Return the handler who signed in, or raise a 403 for anyone else."""
    if handler is None:
        raise HTTPException(403, f"{email} isn't one of UnderCover's claims handlers")
    return handler


def require_senior(handler: Handler, action: str) -> None:
    """Raise a 403 unless the handler can sign off a payout over the limit, which
    it also takes to change the settings or the agent."""
    if not handler.can_approve_over_limit:
        raise HTTPException(
            403,
            f"{handler.name} can't {action}: that takes a handler who can sign off"
            " payouts over the limit",
        )
