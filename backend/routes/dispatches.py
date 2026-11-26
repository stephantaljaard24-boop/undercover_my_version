"""Dispatches as the dashboard sees them."""

from fastapi import APIRouter

from backend import rules
from backend.routes.dependencies import Db
from backend.run_models import Dispatch
from backend.store import runs
from backend.summary import total_cost, total_milliseconds

router = APIRouter()


@router.get("/dispatches/current", operation_id="get_current_dispatch")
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
