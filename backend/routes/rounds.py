"""Rounds of improvement as the dashboard sees them, and what a handler does about
one. A start or a decision is passed to the agent's service, which records it."""

from fastapi import APIRouter, BackgroundTasks
from sqlalchemy import Connection

from backend import agent_service, diffs, round_rules, rules
from backend.round_models import (
    Proposal,
    ProposalRef,
    ProposalView,
    Rejection,
    Round,
    RoundEvaluation,
    RoundStarted,
    RoundView,
)
from backend.routes.dependencies import Db, SignedIn, SignInRequired
from backend.store import proposals, rounds, versions

router = APIRouter()


def proposal_view(conn: Connection, proposal: Proposal) -> ProposalView:
    """A proposal with its diff from the version it was made from."""
    if proposal.kind == "change":
        base = versions.version(conn, proposal.based_on)
        before, after = base.instructions, proposal.instructions or ""
        model, effort = base.model, base.effort
    else:
        before = versions.recipe(conn, proposal.based_on).text
        after, model, effort = proposal.recipe or "", None, None
    return ProposalView(
        **proposal.model_dump(),
        lines=diffs.compare(before, after),
        model_before=model,
        effort_before=effort,
    )


def progress(
    conn: Connection, round_: Round, evaluations: list[RoundEvaluation]
) -> int:
    """How many of the three evaluations of the stage under way have started. The
    current version's may have been run by an earlier round."""
    if round_.stage == "first_evaluations":
        started = rounds.whole_evaluations(conn, round_.base_version)
        return min(len([e for e in started if e.status != "stopped"]), 3)
    return len([e for e in evaluations if e.version == round_.tried_version])


def view(conn: Connection, round_: Round) -> RoundView:
    evaluations = rounds.evaluations(conn, round_.round_id)
    made = proposals.of_round(conn, round_.round_id)
    return RoundView(
        **dict(round_),
        cost=rounds.spent(conn, round_.round_id),
        progress=progress(conn, round_, evaluations),
        evaluations=evaluations,
        proposals=[proposal_view(conn, proposal) for proposal in made],
    )


@router.get("/rounds", operation_id="list_rounds", dependencies=[SignInRequired])
def list_rounds(conn: Db) -> list[RoundView]:
    """List the rounds of improvement, newest first."""
    return [view(conn, round_) for round_ in rounds.all_rounds(conn)]


@router.get(
    "/rounds/{round_id}", operation_id="get_round", dependencies=[SignInRequired]
)
def get_round(round_id: str, conn: Db) -> RoundView:
    """Get one round, with its proposals and evaluations."""
    return view(conn, rounds.get(conn, round_id))


@router.post("/rounds", operation_id="start_round", status_code=202)
def start_round(handler: SignedIn) -> RoundStarted:
    """Ask the agent's service to start a round of improvement."""
    rules.require_senior(handler, "start a round")
    return RoundStarted(round_id=agent_service.start_round(handler.name))


@router.post("/rounds/{round_id}/stop", operation_id="stop_round")
def stop_round(
    round_id: str, handler: SignedIn, tasks: BackgroundTasks, conn: Db
) -> RoundView:
    """Stop an open round, and tell the agent's service."""
    rules.require_senior(handler, "stop a round")
    round_ = rounds.get(conn, round_id)
    round_rules.require_open(round_)
    rounds.close(
        conn,
        round_,
        "stopped",
        f"Stopped by {handler.name}.",
        round_rules.rollback_reason(round_),
    )
    # Sent once the answer is, when this request has given its connection back.
    tasks.add_task(agent_service.stop_round, round_id)
    return view(conn, rounds.get(conn, round_id))


@router.post(
    "/rounds/{round_id}/proposals/{number}/approve",
    operation_id="approve_proposal",
    status_code=202,
)
def approve_proposal(round_id: str, number: int, handler: SignedIn) -> ProposalRef:
    """Approve the proposal a round waits on, through the agent's service."""
    rules.require_senior(handler, "approve the improver's proposals")
    agent_service.approve(round_id, number, handler.name)
    return ProposalRef(number=number)


@router.post(
    "/rounds/{round_id}/proposals/{number}/reject",
    operation_id="reject_proposal",
    status_code=202,
)
def reject_proposal(
    round_id: str, number: int, rejection: Rejection, handler: SignedIn
) -> ProposalRef:
    """Reject the proposal a round waits on, with the reason the improver is told."""
    rules.require_senior(handler, "reject the improver's proposals")
    agent_service.reject(round_id, number, handler.name, rejection.reason)
    return ProposalRef(number=number)
