"""Evaluations: copies of a labelled set, worked by the agent and scored against the
handlers' decisions."""

from decimal import Decimal

from fastapi import APIRouter
from sqlalchemy import Connection

from backend import agent_service, judge, round_rules, rules, scoring
from backend.routes.dependencies import AgentKey, Db, SignedIn, SignInRequired
from backend.run_models import (
    ClaimGrade,
    Evaluation,
    EvaluationClaim,
    EvaluationDetail,
    EvaluationRef,
    EvaluationRun,
    EvaluationStart,
    NewEvaluation,
    NewEvaluationRun,
    Scores,
    SetName,
)
from backend.store import answers, claims, grades, rounds, runs, versions

router = APIRouter()


@router.post(
    "/runs/evaluations", operation_id="create_evaluation", dependencies=[AgentKey]
)
def create_evaluation(evaluation: NewEvaluation, conn: Db) -> NewEvaluationRun:
    """Record a new evaluation, running, with its own copies of a set's claims."""
    versions.version(conn, evaluation.version)
    if evaluation.round_id:
        round_ = rounds.get(conn, evaluation.round_id)
        tested = round_rules.evaluation_version(round_)
        round_rules.require_round_evaluation(evaluation, tested)
    decided = answers.decisions(conn, evaluation.set_name, evaluation.tiny)
    originals = [decision.claim_id for decision in decided]
    records = (
        answers.held_out_records(conn, originals)
        if evaluation.set_name == "held_out"
        else claims.queue_records(conn, originals)
    )
    copies = [rules.copy_of(original, records[original]) for original in originals]
    run_id = rules.new_id("evaluation")
    run = runs.create_evaluation(conn, run_id, evaluation, copies)
    return NewEvaluationRun(**dict(run), claim_ids=[c.claim_id for c in copies])


@router.post("/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(start: EvaluationStart, _: SignedIn) -> EvaluationStart:
    """Ask the agent to start an evaluation with N claim agents at once."""
    agent_service.start_evaluation(start.set_name, start.tiny, start.agents)
    return start


def grade_of(judgement: judge.Judgement | None) -> ClaimGrade | None:
    if judgement is None:
        return None
    return ClaimGrade(
        letter=judgement.letter,
        grade=judgement.grade,
        same_grounds=judgement.same_grounds >= rules.YES_FROM,
        same_section=judgement.same_section >= rules.YES_FROM,
    )


def detail(conn: Connection, run: EvaluationRun) -> EvaluationDetail:
    """An evaluation scored claim by claim, with its measures once it has ended."""
    handlers = {d.claim_id: d for d in answers.decisions(conn, run.set_name, run.tiny)}
    notes = runs.copy_notes(conn, run.run_id)
    judged = grades.of_run(conn, run.run_id)
    ended = run.status != "running"
    scored = []
    for claim in runs.run_claims_of(conn, run.run_id):
        note = notes[claim.claim_id]
        handler = handlers[note.original_id]
        expected = scoring.Answer(handler.decision, handler.payout)
        answer = scoring.answer_of(claim.decision, claim.payout)
        known = ended or claim.decision is not None
        scored.append(
            EvaluationClaim(
                **dict(claim),
                original_id=note.original_id,
                explanation=note.explanation,
                handler_decision=handler.decision,
                handler_payout=handler.payout,
                miss=not scoring.is_right(answer, expected) if known else None,
                grade=grade_of(judged.get(claim.claim_id)),
            )
        )
    run_time = rules.run_milliseconds(run)
    return EvaluationDetail(
        **dict(run),
        claim_count=len(scored),
        measures=scoring.measures(scored, run_time) if ended else None,
        judge_cost=sum((j.cost for j in judged.values()), Decimal(0)),
        claims=scored,
    )


def set_size(conn: Connection, set_name: SetName) -> int:
    """How many claims a whole set holds."""
    return len(answers.decisions(conn, set_name, False))


def round_scores(conn: Connection, version: int, set_name: SetName) -> Scores | None:
    """A version's average scores on a set, over the whole-set evaluations that
    rounds ran and that finished."""
    measured = [
        detail(conn, runs.evaluation(conn, run.run_id)).measures
        for run in rounds.whole_evaluations(conn, version)
        if run.set_name == set_name and run.status == "finished"
    ]
    return scoring.average([measures for measures in measured if measures])


@router.get(
    "/evaluations", operation_id="list_evaluations", dependencies=[SignInRequired]
)
def list_evaluations(conn: Db) -> list[Evaluation]:
    """List the evaluations, newest first, with their measures."""
    return [Evaluation(**dict(detail(conn, run))) for run in runs.evaluations(conn)]


@router.get(
    "/evaluations/{run_id}",
    operation_id="get_evaluation",
    dependencies=[SignInRequired],
)
def get_evaluation(run_id: str, conn: Db) -> EvaluationDetail:
    """Get an evaluation with each claim's answer beside the handler's."""
    return detail(conn, runs.evaluation(conn, run_id))


@router.get(
    "/claims/{claim_id}/evaluation",
    operation_id="get_claim_evaluation",
    dependencies=[SignInRequired],
)
def get_claim_evaluation(claim_id: str, conn: Db) -> EvaluationRef | None:
    """Get the evaluation a claim is a copy for, or nothing for a claim of ours."""
    run_id = claims.claim_row(conn, claim_id)["evaluation_id"]
    return EvaluationRef(run_id=run_id) if run_id else None
