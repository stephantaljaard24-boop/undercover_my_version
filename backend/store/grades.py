"""The queries for the judge's grades of an evaluation's claims."""

from sqlalchemy import Connection, Executable, insert, select

from backend.judge import Judgement
from backend.schema import grades


def insertion(run_id: str, judged: dict[str, Judgement]) -> list[Executable]:
    """The statements that keep a run's grades, for the one transaction that
    finishes it."""
    rows = [
        {"run_id": run_id, "claim_id": claim_id, **judgement.model_dump(mode="json")}
        for claim_id, judgement in judged.items()
    ]
    return [insert(grades).values(rows)] if rows else []


def of_run(conn: Connection, run_id: str) -> dict[str, Judgement]:
    """A run's grades, by claim id."""
    query = select(grades).where(grades.c.run_id == run_id)
    return {
        row["claim_id"]: Judgement.model_validate(dict(row))
        for row in conn.execute(query).mappings()
    }
