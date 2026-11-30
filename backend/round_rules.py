"""What a round of improvement may do at each stage. Who may do it is in rules.py."""

from decimal import Decimal

from fastapi import HTTPException

from backend import spending
from backend.round_models import Proposal, ProposalKind, Round, Stage
from backend.run_models import NewEvaluation

ENDED: tuple[Stage, ...] = ("finished", "stopped")
# A round in these stages waits for a handler, and survives a restart.
WAITING: dict[ProposalKind, Stage] = {
    "change": "change_waiting",
    "recipe": "recipe_waiting",
}
RESTARTED = "The agent's service was restarted."


def refuse(reason: str) -> HTTPException:
    return HTTPException(409, reason)


def require_none_open(open_round: Round | None) -> None:
    if open_round is not None:
        raise refuse(f"Round {open_round.round_id} is already open.")


def require_open(round_: Round) -> None:
    """Raise unless the round is open: an ended round records nothing more."""
    if round_.stage in ENDED:
        raise refuse(f"Round {round_.round_id} is {round_.stage}.")


def require_stage(round_: Round, *stages: Stage) -> None:
    require_open(round_)
    if round_.stage not in stages:
        at = round_.stage.replace("_", " ")
        raise refuse(f"Round {round_.round_id} is at {at}, which doesn't allow that.")


def mid_work(round_: Round) -> bool:
    """True for a round whose work a restart would cut off."""
    return round_.stage not in (*ENDED, *WAITING.values())


def why_not_propose(round_: Round, kind: ProposalKind) -> str | None:
    """Why a round takes no more proposals of a kind, or None while it may.

    A decision on a waiting proposal never changes this answer, which the improver
    asks again as it resumes.
    """
    if kind == "change":
        if round_.tried_version is None:
            return None
        return "This round has already tried a version."
    if round_.new_recipe is not None:
        return "This round has already saved a new recipe."
    if round_.tried_version is not None and round_.kept is None:
        return "Evaluate the new version before improving the recipe."
    return None


def proposable(round_: Round) -> list[ProposalKind]:
    return [kind for kind in WAITING if why_not_propose(round_, kind) is None]


def require_may_propose(round_: Round, kind: ProposalKind) -> None:
    """A round tries at most one version, and saves at most one new recipe."""
    if kind == "change":
        require_stage(round_, "improving")
    else:
        require_stage(round_, "improving", "verdict")
    if reason := why_not_propose(round_, kind):
        raise refuse(reason)


def require_waiting(round_: Round, proposal: Proposal) -> None:
    """Raise unless the round waits for a decision on exactly this proposal."""
    require_open(round_)
    waiting = round_.stage == WAITING[proposal.kind] and proposal.approved is None
    if not waiting:
        raise refuse(f"Proposal {proposal.number} isn't waiting for a decision.")


def stage_after_decision(round_: Round, kind: ProposalKind, approved: bool) -> Stage:
    """Where a decision leaves the round: out of waiting, with work to do."""
    if kind == "change":
        return "evaluating" if approved else "improving"
    return "improving" if round_.kept is None else "verdict"


def evaluation_version(round_: Round) -> int:
    """The version the round's evaluations test at this stage."""
    require_stage(round_, "first_evaluations", "evaluating")
    if round_.stage == "first_evaluations":
        return round_.base_version
    if round_.tried_version is None:
        raise refuse("The approved change hasn't been saved as a version yet.")
    return round_.tried_version


def require_round_evaluation(evaluation: NewEvaluation, tested: int) -> None:
    """A round evaluates whole sets, on the version its stage tests."""
    if evaluation.tiny or evaluation.version != tested:
        raise refuse(f"The round evaluates whole sets on version {tested} now.")


def require_may_start_claim(round_: Round, spent: Decimal) -> None:
    """No new claim starts in a stopped round, or once its limit is spent."""
    require_open(round_)
    if spending.spent_out(round_.settings.round_limit, spent):
        raise refuse(f"Round {round_.round_id} has spent its limit.")


def rollback_reason(round_: Round) -> str | None:
    """Why a version tried and not yet judged is rolled back when its round ends,
    or None if there is none."""
    if round_.tried_version is None or round_.kept is not None:
        return None
    return "Its evaluations didn't finish before the round ended."
