"""The records the agent keeps of a run, a dispatch or an evaluation."""

from fastapi import APIRouter

from backend import rules
from backend.routes.dependencies import Db
from backend.run_models import NewDispatch, Run, RunClaims
from backend.store import runs, versions
from backend.summary import summarize

router = APIRouter()


@router.post("/runs/dispatches", operation_id="create_dispatch")
def create_dispatch(dispatch: NewDispatch, conn: Db) -> Run:
    """Record a new dispatch, which is running."""
    versions.version(conn, dispatch.version)
    run_id = rules.new_run_id("dispatch")
    return runs.create_run(conn, run_id, "dispatch", dispatch)


@router.put("/runs/{run_id}/claims", operation_id="set_run_claims")
def set_run_claims(run_id: str, claims: RunClaims, conn: Db) -> Run:
    """Record the claims a running run is to work, in their order."""
    run = runs.run(conn, run_id)
    rules.require_running(run)
    runs.set_claims(conn, run_id, claims.claim_ids)
    return run


@router.post("/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: str, conn: Db) -> Run:
    """Finish a running run, and build a dispatch's summary from its records."""
    run = runs.run(conn, run_id)
    rules.require_running(run)
    claims = runs.run_claims_of(conn, run_id)
    summary = summarize(claims) if run.kind == "dispatch" else None
    runs.finish_run(conn, run_id, summary)
    return runs.run(conn, run_id)


@router.post("/runs/stop-running", operation_id="stop_running_runs")
def stop_running_runs(conn: Db) -> list[str]:
    """Mark every run still recorded as running as stopped."""
    return runs.stop_running_runs(conn)
