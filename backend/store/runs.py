"""The queries for the agent's runs, and for what its work on claims used."""

import json

from sqlalchemy import Connection, RowMapping, exists, insert, literal, select, update

from backend import schema
from backend.models import Run, Todo
from backend.run_models import ModelCall, WorkTime
from backend.schema import run_claims, runs
from backend.store.statements import found, one, write


def run_of(conn: Connection, row: RowMapping) -> Run:
    started = conn.execute(
        select(run_claims.c.claim_id)
        .where(run_claims.c.run_id == row["run_id"])
        .order_by(run_claims.c.id)
    )
    return Run(
        run_id=row["run_id"],
        claim_limit=row["claim_limit"],
        todos=json.loads(row["todos"]),
        summary=row["summary"],
        finished=row["finished"],
        started=[r[0] for r in started],
    )


def run(conn: Connection, run_id: int) -> Run:
    query = select(runs).where(runs.c.run_id == run_id)
    return run_of(conn, found(one(conn, query), run_id))


def start_run(conn: Connection, claim_limit: int) -> Run:
    insert_run = (
        insert(runs).values(claim_limit=claim_limit, todos="[]").returning(runs)
    )
    row = conn.execute(insert_run).mappings().one()
    conn.commit()
    return run_of(conn, row)


def current_run(conn: Connection) -> Run | None:
    row = one(conn, select(runs).order_by(runs.c.run_id.desc()).limit(1))
    return run_of(conn, row) if row else None


def update_run(conn: Connection, run_id: int, **values: object) -> Run:
    run(conn, run_id)
    write(conn, update(runs).where(runs.c.run_id == run_id).values(**values))
    return run(conn, run_id)


def set_todos(conn: Connection, run_id: int, todos: list[Todo]) -> Run:
    return update_run(
        conn, run_id, todos=json.dumps([todo.model_dump() for todo in todos])
    )


def finish_run(conn: Connection, run_id: int, summary: str) -> Run:
    return update_run(conn, run_id, summary=summary, finished=True)


def add_run_claim(conn: Connection, run_id: int, claim_id: str) -> Run:
    """Record that a run started a claim, once."""
    run(conn, run_id)
    already = exists().where(
        run_claims.c.run_id == run_id, run_claims.c.claim_id == claim_id
    )
    new = select(literal(run_id), literal(claim_id)).where(~already)
    write(conn, insert(run_claims).from_select(["run_id", "claim_id"], new))
    return run(conn, run_id)


def add_model_call(conn: Connection, claim_id: str, call: ModelCall) -> None:
    values = {**call.model_dump(mode="json"), "claim_id": claim_id}
    write(conn, insert(schema.model_calls).values(**values))


def add_work_time(conn: Connection, claim_id: str, work: WorkTime) -> None:
    values = {**work.model_dump(), "claim_id": claim_id}
    write(conn, insert(schema.work_times).values(**values))
