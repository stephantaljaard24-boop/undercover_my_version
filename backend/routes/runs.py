"""The records the agent keeps of a run, a dispatch or an evaluation."""

from anyio import to_thread
from fastapi import APIRouter
from sqlalchemy import Connection

from backend import grading, judge, rules
from backend.db import borrowed
from backend.routes.dependencies import AgentKey, Db
from backend.run_models import NewDispatch, Run, RunClaims
from backend.store import grades, runs, versions
from backend.summary import summarize

router = APIRouter(dependencies=[AgentKey])


@router.post("/runs/dispatches", operation_id="create_dispatch")
def create_dispatch(dispatch: NewDispatch, conn: Db) -> Run:
    """Record a new dispatch, which is running."""
    versions.version(conn, dispatch.version)
    run_id = rules.new_id("dispatch")
    return runs.create_run(conn, run_id, "dispatch", dispatch)


@router.put("/runs/{run_id}/claims", operation_id="set_run_claims")
def set_run_claims(run_id: str, claims: RunClaims, conn: Db) -> Run:
    """Record the claims a running run is to work, in their order."""
    run = runs.run(conn, run_id)
    rules.require_running(run)
    runs.set_claims(conn, run_id, claims.claim_ids)
    return run


def to_grade(conn: Connection, run_id: str) -> dict[str, judge.Case | None] | None:
    """What a running run has to put to the judge: nothing for a dispatch.

    None for a round's evaluation with claims that never started, as when the
    round's limit is spent: it is marked stopped, and is not graded.
    """
    run = runs.run(conn, run_id)
    rules.require_running(run)
    if run.kind == "dispatch":
        return {}
    evaluation = runs.evaluation(conn, run_id)
    if evaluation.round_id and runs.never_started(conn, run_id):
        runs.stop_run(conn, run_id)
        return None
    return grading.cases(conn, evaluation)


def complete(conn: Connection, run_id: str, judged: dict[str, judge.Judgement]) -> Run:
    """Mark a run that is still running as finished, with its summary and grades."""
    run = runs.run(conn, run_id)
    rules.require_running(run)
    claims = runs.run_claims_of(conn, run_id)
    summary = summarize(claims) if run.kind == "dispatch" else None
    runs.finish_run(conn, run_id, summary, *grades.insertion(run_id, judged))
    return runs.run(conn, run_id)


@router.post("/runs/{run_id}/finish", operation_id="finish_run")
async def finish_run(run_id: str) -> Run:
    """Finish a running run, grading an evaluation and summarizing a dispatch."""
    # No connection is held while the judge is asked, which takes seconds.
    async with borrowed() as conn:
        asked = await to_thread.run_sync(to_grade, conn, run_id)
        if asked is None:
            return await to_thread.run_sync(runs.run, conn, run_id)
    judged = await grading.grade(asked) if asked else {}
    async with borrowed() as conn:
        return await to_thread.run_sync(complete, conn, run_id, judged)


@router.post("/runs/stop-running", operation_id="stop_running_runs")
def stop_running_runs(conn: Db) -> list[str]:
    """Mark every run still recorded as running as stopped."""
    return runs.stop_running_runs(conn)
