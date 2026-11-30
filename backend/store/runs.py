"""The queries for runs, the claims they work and what the work used."""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    Connection,
    Executable,
    RowMapping,
    delete,
    insert,
    select,
    update,
)

from backend import schema
from backend.run_models import (
    Copy,
    CopyNote,
    EvaluationRun,
    ModelCall,
    NewDispatch,
    NewEvaluation,
    Run,
    RunClaim,
    RunKind,
    Summary,
    WorkTime,
)
from backend.schema import claims, decisions, model_calls, run_claims, runs, work_times
from backend.store.claims import insert_copies
from backend.store.statements import found, one, write


def now() -> str:
    return datetime.now(UTC).isoformat()


def run_row(conn: Connection, run_id: str) -> RowMapping:
    """Return a run's row, or raise a 404."""
    query = select(runs).where(runs.c.run_id == run_id)
    return found(one(conn, query), run_id)


def run(conn: Connection, run_id: str) -> Run:
    return Run(**run_row(conn, run_id))


def latest_run(conn: Connection, kind: RunKind) -> Run | None:
    query = select(runs).where(runs.c.kind == kind).order_by(runs.c.number.desc())
    row = one(conn, query.limit(1))
    return Run(**row) if row else None


def create_run(
    conn: Connection,
    run_id: str,
    kind: RunKind,
    settings: NewDispatch,
    *also: Executable,
) -> Run:
    """Store a new run, which is running, with whatever else it starts with."""
    values = {**settings.model_dump(), "run_id": run_id, "kind": kind}
    new = insert(runs).values(**values, status="running", started_at=now())
    write(conn, new, *also)
    return run(conn, run_id)


def create_evaluation(
    conn: Connection, run_id: str, settings: NewEvaluation, copies: list[Copy]
) -> Run:
    """Store a new evaluation and its copies, each with the claim it came from."""
    worked = [
        {"run_id": run_id, "claim_id": c.claim_id, "original_id": c.original_id}
        for c in copies
    ]
    return create_run(
        conn,
        run_id,
        "evaluation",
        settings,
        insert_copies(run_id, copies),
        insert(run_claims).values(worked),
    )


def evaluations(conn: Connection) -> list[EvaluationRun]:
    """Every evaluation, newest first."""
    query = select(runs).where(runs.c.kind == "evaluation")
    rows = conn.execute(query.order_by(runs.c.number.desc())).mappings()
    return [EvaluationRun(**row) for row in rows]


def evaluation(conn: Connection, run_id: str) -> EvaluationRun:
    """One evaluation, or a 404 for any other run."""
    query = select(runs).where(runs.c.run_id == run_id, runs.c.kind == "evaluation")
    return EvaluationRun(**found(one(conn, query), run_id))


def copy_notes(conn: Connection, run_id: str) -> dict[str, CopyNote]:
    """For each copy of an evaluation, its original and the agent's decision."""
    query = (
        select(
            run_claims.c.claim_id,
            run_claims.c.original_id,
            decisions.c.decision,
            decisions.c.explanation,
            decisions.c.policy_section,
        )
        .select_from(
            run_claims.outerjoin(
                decisions, decisions.c.claim_id == run_claims.c.claim_id
            )
        )
        .where(run_claims.c.run_id == run_id)
    )
    notes = (CopyNote(**row) for row in conn.execute(query).mappings())
    return {note.claim_id: note for note in notes}


def set_claims(conn: Connection, run_id: str, claim_ids: list[str]) -> None:
    """Replace the claims a run works, in their order."""
    statements = [delete(run_claims).where(run_claims.c.run_id == run_id)]
    rows = [{"run_id": run_id, "claim_id": claim_id} for claim_id in claim_ids]
    if rows:
        write(conn, *statements, insert(run_claims).values(rows))
    else:
        write(conn, *statements)


def finish_run(
    conn: Connection, run_id: str, summary: Summary | None, *also: Executable
) -> None:
    """Finish a run, in one transaction with whatever else its end records."""
    text = summary.model_dump_json() if summary else None
    values = {"status": "finished", "finished_at": now(), "summary": text}
    write(conn, update(runs).where(runs.c.run_id == run_id).values(**values), *also)


def never_started(conn: Connection, run_id: str) -> bool:
    """True when some claim of a run was never started."""
    query = (
        select(claims.c.claim_id)
        .join(run_claims, run_claims.c.claim_id == claims.c.claim_id)
        .where(run_claims.c.run_id == run_id, claims.c.started_at.is_(None))
    )
    return conn.execute(query.limit(1)).first() is not None


def stop_run(conn: Connection, run_id: str) -> None:
    write(conn, update(runs).where(runs.c.run_id == run_id).values(status="stopped"))


def stop_running_runs(conn: Connection) -> list[str]:
    """Mark every run recorded as running as stopped, and return their ids."""
    running = runs.c.status == "running"
    stopped = update(runs).where(running).values(status="stopped")
    ids = list(conn.execute(stopped.returning(runs.c.run_id)).scalars())
    conn.commit()
    return ids


def summary_of(conn: Connection, run_id: str) -> Summary | None:
    text = run_row(conn, run_id)["summary"]
    return Summary.model_validate_json(text) if text else None


def run_claims_of(conn: Connection, run_id: str) -> list[RunClaim]:
    """A run's claims in order, each with where it stands and what the run spent."""
    costs: defaultdict[str, Decimal] = defaultdict(Decimal)
    for row in conn.execute(select(model_calls).where(model_calls.c.run_id == run_id)):
        costs[row.claim_id] += Decimal(row.cost)
    times: defaultdict[str, int] = defaultdict(int)
    for row in conn.execute(select(work_times).where(work_times.c.run_id == run_id)):
        times[row.claim_id] += row.milliseconds
    query = (
        select(
            claims.c.claim_id,
            claims.c.status,
            claims.c.started_at,
            decisions.c.decision,
            decisions.c.payout,
        )
        .select_from(
            run_claims.join(
                claims, claims.c.claim_id == run_claims.c.claim_id
            ).outerjoin(decisions, decisions.c.claim_id == claims.c.claim_id)
        )
        .where(run_claims.c.run_id == run_id)
        .order_by(run_claims.c.id)
    )
    return [
        RunClaim(
            **row,
            cost=costs[row["claim_id"]],
            milliseconds=times[row["claim_id"]],
        )
        for row in conn.execute(query).mappings()
    ]


def add_model_call(conn: Connection, claim_id: str, call: ModelCall) -> None:
    values = {**call.model_dump(mode="json"), "claim_id": claim_id}
    write(conn, insert(schema.model_calls).values(**values))


def add_work_time(conn: Connection, claim_id: str, work: WorkTime) -> None:
    values = {**work.model_dump(), "claim_id": claim_id}
    write(conn, insert(schema.work_times).values(**values))
