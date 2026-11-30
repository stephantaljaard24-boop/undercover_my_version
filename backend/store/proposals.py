"""The queries for the improver's proposals, and for the versions saved from them."""

from sqlalchemy import Connection, Executable, func, insert, select, update

from backend.round_models import (
    NewChange,
    NewRecipe,
    Proposal,
    ProposalDecision,
    Round,
    Stage,
)
from backend.schema import proposals, recipes, versions
from backend.store.rounds import change, now
from backend.store.statements import found, one, write

# Whose versions the saved proposals are.
IMPROVER = "The improver"


def of_round(conn: Connection, round_id: str) -> list[Proposal]:
    """A round's proposals, oldest first."""
    query = select(proposals).where(proposals.c.round_id == round_id)
    rows = conn.execute(query.order_by(proposals.c.number)).mappings()
    return [Proposal(**row) for row in rows]


def get(conn: Connection, round_id: str, number: int) -> Proposal:
    query = select(proposals).where(
        proposals.c.round_id == round_id, proposals.c.number == number
    )
    return Proposal(**found(one(conn, query), f"Proposal {number} of {round_id}"))


def add(
    conn: Connection,
    round_id: str,
    proposed: NewChange | NewRecipe,
    based_on: int,
    stage: Stage,
) -> int:
    """Record a proposal, which the round then waits on. Returns its number."""
    last = select(func.max(proposals.c.number)).where(proposals.c.round_id == round_id)
    number = (conn.scalar(last) or 0) + 1
    kind = "change" if isinstance(proposed, NewChange) else "recipe"
    values = {
        **proposed.model_dump(),
        "round_id": round_id,
        "number": number,
        "kind": kind,
        "based_on": based_on,
        "proposed_at": now(),
    }
    write(conn, insert(proposals).values(**values), change(round_id, stage=stage))
    return number


def mark(round_id: str, number: int, **values: object) -> Executable:
    row = (proposals.c.round_id == round_id) & (proposals.c.number == number)
    return update(proposals).where(row).values(**values)


def decide(
    conn: Connection,
    round_id: str,
    number: int,
    decision: ProposalDecision,
    stage: Stage,
) -> None:
    """Record a handler's decision, which takes the round out of waiting."""
    values = {
        "approved": decision.approved,
        "decided_by": decision.handler,
        "decided_at": now(),
        "rejection": None if decision.approved else decision.reason,
    }
    write(conn, mark(round_id, number, **values), change(round_id, stage=stage))


def origin(proposal: Proposal) -> dict[str, object]:
    """Where a version saved from a proposal came from."""
    return {
        "reason": proposal.reason,
        "proposed_by": IMPROVER,
        "approved_by": proposal.decided_by,
        "created_at": now(),
        "based_on": proposal.based_on,
    }


def save_version(conn: Connection, round_: Round, proposal: Proposal) -> int:
    """Save the version an approved change proposed, for the round to try."""
    values = proposal.model_dump(include={"instructions", "model", "effort"})
    statement = insert(versions).values(**values, **origin(proposal))
    number = conn.execute(statement.returning(versions.c.version)).scalar_one()
    write(
        conn,
        mark(round_.round_id, proposal.number, saved=number),
        change(round_.round_id, tried_version=number),
    )
    return number


def save_recipe(conn: Connection, round_: Round, proposal: Proposal) -> int:
    """Save the new recipe an approved proposal gave."""
    statement = insert(recipes).values(text=proposal.recipe, **origin(proposal))
    number = conn.execute(statement.returning(recipes.c.version)).scalar_one()
    write(
        conn,
        mark(round_.round_id, proposal.number, saved=number),
        change(round_.round_id, new_recipe=number),
    )
    return number
