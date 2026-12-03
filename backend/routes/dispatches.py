"""Dispatches as the dashboard sees them: starting one, and the latest."""

from fastapi import APIRouter

from backend import agent_service, rules
from backend.routes.dependencies import Db, SignedIn, SignInRequired
from backend.run_models import Dispatch, DispatchStart
from backend.store import runs
from backend.summary import total_cost, total_milliseconds

router = APIRouter()


@router.post("/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(start: DispatchStart, _: SignedIn) -> DispatchStart:
    """Ask the agent to start a dispatch with N claim agents at once."""
    agent_service.start_dispatch(start.agents)
    return start


@router.get(
    "/dispatches/current",
    operation_id="get_current_dispatch",
    dependencies=[SignInRequired],
)
def get_current_dispatch(conn: Db) -> Dispatch | None:
    """Get the latest dispatch with its claims, cost, time and summary."""
    run = runs.latest_run(conn, "dispatch")
    if run is None:
        return None
    claims = runs.run_claims_of(conn, run.run_id)
    return Dispatch(
        **dict(run),
        claims=claims,
        cost=total_cost(claims),
        milliseconds=total_milliseconds(claims),
        run_milliseconds=rules.run_milliseconds(run),
        summary=runs.summary_of(conn, run.run_id),
    )
