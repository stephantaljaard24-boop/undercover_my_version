"""A round's new versions and their evaluations: what to run, what it may cost, the
version saved from an approved proposal and the verdict on it."""

from decimal import Decimal

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection

from backend import allowed_models, round_rules, spending, verdict
from backend.round_models import (
    Judged,
    Plan,
    PlanRequest,
    Proposal,
    ProposalKind,
    Round,
    Verdict,
)
from backend.routes.dependencies import AgentKey, Db
from backend.routes.evaluations import round_scores, set_size
from backend.routes.versions import configuration_of
from backend.run_models import SetName
from backend.store import proposals, rounds, versions
from backend.version_models import Recipe, Version

router = APIRouter(dependencies=[AgentKey])

# The whole-set evaluations a version is scored by.
SCORED_BY: tuple[SetName, ...] = ("evaluation", "held_out", "held_out")


def missing(conn: Connection, version: int) -> list[SetName]:
    """The evaluations a version still lacks of those it is scored by."""
    done = [
        run.set_name
        for run in rounds.whole_evaluations(conn, version)
        if run.status == "finished"
    ]
    wanted: list[SetName] = list(SCORED_BY)
    for set_name in done:
        if set_name in wanted:
            wanted.remove(set_name)
    return wanted


def estimate(conn: Connection, version: Version, sets: list[SetName]) -> Decimal | None:
    """What the evaluations are likely to cost, or None with nothing to go by."""
    current = versions.current(conn)
    per_claim = spending.cost_per_claim(
        version.model,
        current.model,
        rounds.highest_costs(conn),
        {model.model: model for model in allowed_models.allowed()},
    )
    if per_claim is None:
        return None
    return per_claim * sum(set_size(conn, set_name) for set_name in sets)


def afford(conn: Connection, round_: Round, version: Version, sets: list[SetName]):
    """Raise a 409 for evaluations likely to cost more than the round has left,
    rolling back a new version that it can't afford to try."""
    left = spending.left(
        round_.settings.round_limit, rounds.spent(conn, round_.round_id)
    )
    likely = estimate(conn, version, sets)
    if likely is None or likely <= left:
        return
    reason = (
        f"The evaluations could cost about ${likely:.2f}, and ${left:.2f} of the "
        "round's limit is left."
    )
    if version.version == round_.tried_version:
        why = f"The round couldn't afford its evaluations. {reason}"
        rounds.record_verdict(conn, round_, rounds.rolled_back(why))
    raise HTTPException(409, reason)


@router.post("/runs/rounds/{round_id}/plan", operation_id="plan_evaluations")
def plan_evaluations(round_id: str, asked: PlanRequest, conn: Db) -> Plan:
    """Say which evaluations a round runs next, if it can afford them."""
    round_ = rounds.get(conn, round_id)
    if asked.purpose == "first":
        round_rules.require_stage(round_, "first_evaluations")
        version = versions.version(conn, round_.base_version)
        sets = missing(conn, version.version)
    else:
        round_rules.require_stage(round_, "evaluating")
        number = round_rules.evaluation_version(round_)
        version = versions.version(conn, number)
        if rounds.whole_evaluations(conn, number):
            raise HTTPException(409, "The version's evaluations have already started.")
        sets = list(SCORED_BY)
    if sets:
        afford(conn, round_, version, sets)
    return Plan(configuration=configuration_of(version), sets=sets)


def approved(conn: Connection, round_: Round, kind: ProposalKind) -> Proposal:
    """The approved proposal of a kind that hasn't been saved yet, or a 409 that
    says why there is none."""
    for proposal in proposals.of_round(conn, round_.round_id):
        if proposal.kind == kind and proposal.approved and proposal.saved is None:
            return proposal
    reason = round_rules.why_not_propose(round_, kind)
    raise HTTPException(409, reason or f"No new {kind} has been approved.")


@router.post("/runs/rounds/{round_id}/version", operation_id="save_approved_version")
def save_approved_version(round_id: str, conn: Db) -> Version:
    """Save the version of the change a handler approved, for the round to try."""
    round_ = rounds.get(conn, round_id)
    round_rules.require_open(round_)
    saved = proposals.save_version(conn, round_, approved(conn, round_, "change"))
    return versions.version(conn, saved)


@router.post("/runs/rounds/{round_id}/recipe", operation_id="save_approved_recipe")
def save_approved_recipe(round_id: str, conn: Db) -> Recipe:
    """Save the recipe a handler approved."""
    round_ = rounds.get(conn, round_id)
    round_rules.require_open(round_)
    saved = proposals.save_recipe(conn, round_, approved(conn, round_, "recipe"))
    return versions.recipe(conn, saved)


@router.post("/runs/rounds/{round_id}/verdict", operation_id="judge_round")
def judge_round(round_id: str, conn: Db) -> Verdict:
    """Keep or roll back the tried version by the rule, from its held-out scores."""
    round_ = rounds.get(conn, round_id)
    round_rules.require_stage(round_, "evaluating")
    tried = round_rules.evaluation_version(round_)
    before = round_scores(conn, round_.base_version, "held_out")
    after = round_scores(conn, tried, "held_out")
    if missing(conn, tried) or before is None or after is None:
        kept, why = False, "Its three evaluations didn't all finish."
    else:
        kept, why = verdict.keep_or_roll_back(after, before, round_.settings)
    judged = Judged(kept=kept, why=why, held_out_before=before, held_out_after=after)
    rounds.record_verdict(conn, round_, judged)
    return Verdict(
        **dict(judged), evaluation_after=round_scores(conn, tried, "evaluation")
    )
