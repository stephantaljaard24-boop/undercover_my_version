"""What the improver reads: the current version and its mistakes on the evaluation
set, the earlier rounds and the rules. Of the held-out set it holds scores only."""

import json

from fastapi import APIRouter
from sqlalchemy import Connection

from backend import allowed_models, scoring, spending, verdict
from backend.judge import Judgement
from backend.result_models import (
    AgentsView,
    EarlierRound,
    EvaluationSet,
    HandlersView,
    Results,
    Reviewed,
)
from backend.round_models import Round
from backend.routes.dependencies import AgentKey, Db
from backend.routes.evaluations import grade_of, round_scores
from backend.routes.versions import configuration_of
from backend.run_models import CopyNote, HandlerDecision, RunClaim
from backend.store import claims, grades, proposals, rounds, runs, versions
from backend.store.answers import evaluation_set

router = APIRouter(dependencies=[AgentKey])

# How many of the right answers the judge graded lowest the improver sees.
LEAST_WELL = 5


def reviewed(
    claim: RunClaim,
    note: CopyNote,
    handler: HandlerDecision,
    summary: str,
    judgement: Judgement | None,
) -> Reviewed:
    """One claim with the agent's answer beside the handlers', and the grade."""
    return Reviewed(
        claim_id=handler.claim_id,
        summary=summary,
        agent=AgentsView(
            decision=claim.decision,
            payout=claim.payout,
            rationale=note.explanation,
            section=note.policy_section,
        ),
        handler=HandlersView(**handler.model_dump(exclude={"claim_id"})),
        judge=grade_of(judgement),
    )


def mistakes(conn: Connection, version: int) -> EvaluationSet:
    """From the latest finished evaluation of the version on the evaluation set: the
    wrong claims, and the right ones the judge graded lowest."""
    latest = [
        run
        for run in rounds.whole_evaluations(conn, version)
        if run.set_name == "evaluation" and run.status == "finished"
    ]
    if not latest:
        return EvaluationSet(wrong=[], explained_least_well=[])
    run_id = latest[-1].run_id
    handlers = {decision.claim_id: decision for decision in evaluation_set(conn)}
    records = claims.queue_records(conn, list(handlers))
    notes = runs.copy_notes(conn, run_id)
    judged = grades.of_run(conn, run_id)
    wrong: list[Reviewed] = []
    right: list[tuple[Judgement, Reviewed]] = []
    for claim in runs.run_claims_of(conn, run_id):
        note = notes[claim.claim_id]
        handler = handlers[note.original_id]
        judgement = judged.get(claim.claim_id)
        summary = json.loads(records[note.original_id])["summary"]
        one = reviewed(claim, note, handler, summary, judgement)
        answer = scoring.answer_of(claim.decision, claim.payout)
        expected = scoring.Answer(handler.decision, handler.payout)
        if not scoring.is_right(answer, expected):
            wrong.append(one)
        elif judgement:
            right.append((judgement, one))
    right.sort(key=lambda pair: pair[0].grade)
    return EvaluationSet(
        wrong=wrong, explained_least_well=[one for _, one in right[:LEAST_WELL]]
    )


def earlier(conn: Connection, round_: Round) -> EarlierRound:
    """What an earlier round tried and how it ended."""
    made = proposals.of_round(conn, round_.round_id)
    tried = (
        versions.version(conn, round_.tried_version) if round_.tried_version else None
    )
    return EarlierRound(
        recipe_version=round_.recipe_version,
        version=round_.tried_version,
        model=tried.model if tried else None,
        effort=tried.effort if tried else None,
        reason=tried.reason if tried else None,
        kept=round_.kept,
        why=round_.why,
        held_out_before=round_.before,
        held_out_after=round_.after,
        rejections=[p.rejection for p in made if p.rejection],
        ending=round_.ending,
    )


@router.get("/runs/rounds/{round_id}/results", operation_id="get_improver_results")
def get_improver_results(round_id: str, conn: Db) -> Results:
    """Get what the improver works from in a round."""
    round_ = rounds.get(conn, round_id)
    current = versions.version(conn, round_.base_version)
    spent = rounds.spent(conn, round_id)
    before_this = [r for r in rounds.all_rounds(conn) if r.round_id != round_id]
    return Results(
        current_version=configuration_of(current),
        evaluation_scores=round_scores(conn, current.version, "evaluation"),
        held_out_scores=round_scores(conn, current.version, "held_out"),
        evaluation_set=mistakes(conn, current.version),
        earlier_rounds=[earlier(conn, r) for r in reversed(before_this)],
        objectives_on_the_held_out_set=round_.settings.floors,
        noise=round_.settings.noise,
        tolerance=round_.settings.tolerance,
        rule=verdict.RULE,
        spending_limit=round_.settings.round_limit,
        left_to_spend=spending.left(round_.settings.round_limit, spent),
        models_allowed=allowed_models.allowed(),
    )
