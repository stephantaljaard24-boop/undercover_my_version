"""The queries for the answer key: the handlers' decisions and the held-out claims.

Only the routes for evaluations may import this module.
"""

from sqlalchemy import Connection, select

from backend.run_models import HandlerDecision, SetName
from backend.schema import handler_decisions, held_out_claims


def decisions(conn: Connection, set_name: SetName, tiny: bool) -> list[HandlerDecision]:
    """The handlers' decisions on a set, whole or tiny, in the order of its claims."""
    table = handler_decisions
    query = select(table).where(table.c.set_name == set_name).order_by(table.c.claim_id)
    if tiny:
        query = query.where(table.c.tiny)
    return [HandlerDecision(**row) for row in conn.execute(query).mappings()]


def held_out_records(conn: Connection, claim_ids: list[str]) -> dict[str, str]:
    """The records of held-out claims, by claim id."""
    table = held_out_claims
    query = select(table.c.claim_id, table.c.data).where(
        table.c.claim_id.in_(claim_ids)
    )
    return {row.claim_id: row.data for row in conn.execute(query)}
