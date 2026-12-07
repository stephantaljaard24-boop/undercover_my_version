"""The payout calculation each attempt on a claim last made."""

from sqlalchemy import Connection, delete, insert, select

from backend.models import Calculation
from backend.schema import calculations
from backend.store.statements import write


def save(
    conn: Connection, claim_id: str, thread_id: str, calculation: Calculation
) -> None:
    """Keep a calculation as the attempt's latest, in place of an earlier one."""
    same = (calculations.c.claim_id == claim_id) & (
        calculations.c.thread_id == thread_id
    )
    write(
        conn,
        delete(calculations).where(same),
        insert(calculations).values(
            claim_id=claim_id,
            thread_id=thread_id,
            data=calculation.model_dump_json(),
        ),
    )


def latest(
    conn: Connection, claim_id: str, thread_id: str | None
) -> Calculation | None:
    """The attempt's latest calculation, or None if it made none."""
    if thread_id is None:
        return None
    query = select(calculations.c.data).where(
        calculations.c.claim_id == claim_id, calculations.c.thread_id == thread_id
    )
    data = conn.execute(query).scalar_one_or_none()
    return Calculation.model_validate_json(data) if data else None
