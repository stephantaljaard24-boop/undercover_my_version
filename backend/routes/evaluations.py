"""Evaluations: copies of a labelled set, worked by the agent and scored against the
handlers' decisions."""

from fastapi import APIRouter
from sqlalchemy import Connection

from backend import agent_service, rules, scoring
from backend.routes.dependencies import Db, SignedIn
from backend.run_models import (
    Evaluation,
    EvaluationClaim,
    EvaluationDetail,
    EvaluationRef,
    EvaluationRun,
    EvaluationStart,
    NewEvaluation,
    NewEvaluationRun,
)
from backend.store import answers, claims, runs, versions

router = APIRouter()


@router.post("/runs/evaluations", operation_id="create_evaluation")
def create_evaluation(evaluation: NewEvaluation, conn: Db) -> NewEvaluationRun:
    """Record a new evaluation, running, with its own copies of a set's claims."""
    versions.version(conn, evaluation.version)
    decided = answers.decisions(conn, evaluation.set_name, evaluation.tiny)
    originals = [decision.claim_id for decision in decided]
    records = (
        answers.held_out_records(conn, originals)
        if evaluation.set_name == "held_out"
        else claims.queue_records(conn, originals)
    )
    copies = [rules.copy_of(original, records[original]) for original in originals]
    run_id = rules.new_run_id("evaluation")
    run = runs.create_evaluation(conn, run_id, evaluation, copies)
    return NewEvaluationRun(**dict(run), claim_ids=[c.claim_id for c in copies])


@router.post("/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(start: EvaluationStart, _: SignedIn) -> EvaluationStart:
    """Ask the agent to start an evaluation with N claim agents at once."""
    agent_service.start_evaluation(start.set_name, start.tiny, start.agents)
    return start


def detail(conn: Connection, run: EvaluationRun) -> EvaluationDetail:
    """An evaluation scored claim by claim, with its measures once it has ended."""
    handlers = {d.claim_id: d for d in answers.decisions(conn, run.set_name, run.tiny)}
    notes = runs.copy_notes(conn, run.run_id)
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
            )
        )
    run_time = rules.run_milliseconds(run)
    return EvaluationDetail(
        **dict(run),
        claim_count=len(scored),
        measures=scoring.measures(scored, run_time) if ended else None,
        claims=scored,
    )


@router.get("/evaluations", operation_id="list_evaluations")
def list_evaluations(conn: Db) -> list[Evaluation]:
    """List the evaluations, newest first, with their measures."""
    return [Evaluation(**dict(detail(conn, run))) for run in runs.evaluations(conn)]


@router.get("/evaluations/{run_id}", operation_id="get_evaluation")
def get_evaluation(run_id: str, conn: Db) -> EvaluationDetail:
    """Get an evaluation with each claim's answer beside the handler's."""
    return detail(conn, runs.evaluation(conn, run_id))


@router.get("/claims/{claim_id}/evaluation", operation_id="get_claim_evaluation")
def get_claim_evaluation(claim_id: str, conn: Db) -> EvaluationRef | None:
    """Get the evaluation a claim is a copy for, or nothing for a claim of ours."""
    run_id = claims.claim_row(conn, claim_id)["evaluation_id"]
    return EvaluationRef(run_id=run_id) if run_id else None
