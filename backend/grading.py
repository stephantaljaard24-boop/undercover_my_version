"""Grading the explanations of an evaluation's claims against the handlers' reasons."""

import asyncio
from decimal import Decimal

from sqlalchemy import Connection

from backend import allowed_models, judge
from backend.run_models import EvaluationRun
from backend.store import answers, runs

# The grade of a claim the agent didn't decide, which nobody is asked about.
NOT_DECIDED = judge.Judgement(
    letter="F",
    grade=Decimal(0),
    same_grounds=Decimal(0),
    same_section=Decimal(0),
    cost=Decimal(0),
)


def cases(conn: Connection, run: EvaluationRun) -> dict[str, judge.Case | None]:
    """Each claim of an evaluation, with the case to put to the judge, or None for
    a claim the agent didn't decide. None at all when the judge isn't to be asked,
    as with a free model."""
    if allowed_models.free_model():
        return {}
    decided = answers.decisions(conn, run.set_name, run.tiny)
    handlers = {decision.claim_id: decision for decision in decided}
    found: dict[str, judge.Case | None] = {}
    for claim_id, note in runs.copy_notes(conn, run.run_id).items():
        if note.decision is None:
            found[claim_id] = None
            continue
        handler = handlers[note.original_id]
        found[claim_id] = judge.Case(
            handler=judge.HandlersAnswer(
                decision=handler.decision,
                reason=handler.reason,
                reference=handler.reference,
            ),
            agent=judge.AgentsAnswer(
                decision=note.decision,
                rationale=note.explanation or "",
                section=note.policy_section or "",
            ),
        )
    return found


async def grade(
    asked: dict[str, judge.Case | None],
) -> dict[str, judge.Judgement]:
    """Put every case to the judge at once. A claim it couldn't grade is left out."""
    async with judge.client() as openrouter:

        async def one(case: judge.Case | None) -> judge.Judgement | None:
            return NOT_DECIDED if case is None else await judge.ask(openrouter, case)

        results = await asyncio.gather(*(one(case) for case in asked.values()))
    return {
        claim_id: judgement
        for claim_id, judgement in zip(asked, results, strict=True)
        if judgement is not None
    }
