"""What the agent's service records about a round of improvement. Open until the
agent has a key of its own, in Week 3."""

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from sqlalchemy import Connection

from backend import allowed_models, round_rules, rules
from backend.data import instructions
from backend.round_models import (
    Ending,
    ModelUse,
    NewChange,
    NewRecipe,
    OpeningRound,
    ProposalDecision,
    ProposalRef,
    RoundSettings,
    RoundStart,
    RoundState,
    StageChange,
)
from backend.routes.dependencies import AgentKey, Db
from backend.store import proposals, rounds, settings, versions

router = APIRouter(dependencies=[AgentKey])


def state(conn: Connection, round_id: str) -> RoundState:
    """The round as the service needs it."""
    round_ = rounds.get(conn, round_id)
    return RoundState(
        **round_.model_dump(
            include={"round_id", "stage", "base_version", "tried_version"}
        ),
        new_recipe=round_.new_recipe,
        recipe=versions.recipe(conn, round_.recipe_version).text,
        agents=round_.settings.agents,
        judged=round_.kept is not None,
        may_propose=round_rules.proposable(round_),
        spent=rounds.spent(conn, round_id),
        limit=round_.settings.round_limit,
        models=allowed_models.allowed(),
    )


@router.get(
    "/instructions/improver",
    operation_id="get_improver_instructions",
    response_class=PlainTextResponse,
)
def get_improver_instructions() -> str:
    """Get the instructions around the improver's recipe."""
    return instructions("improver.md")


@router.post("/runs/rounds", operation_id="create_round")
def create_round(start: RoundStart, conn: Db) -> RoundState:
    """Record a new round, with the recipe, settings and version it starts from."""
    round_rules.require_none_open(rounds.open_round(conn))
    current = settings.current(conn)
    working_to = RoundSettings(
        **current.model_dump(include=set(RoundSettings.model_fields))
    )
    opening = OpeningRound(
        round_id=rules.new_id("round"),
        started_by=start.handler,
        recipe_version=versions.all_recipes(conn)[0].version,
        base_version=versions.current(conn).version,
        settings=working_to,
    )
    rounds.create(conn, opening)
    return state(conn, opening.round_id)


@router.get("/runs/rounds/{round_id}", operation_id="get_round_state")
def get_round_state(round_id: str, conn: Db) -> RoundState:
    """Get a round as the agent's service needs it."""
    return state(conn, round_id)


@router.post("/runs/rounds/{round_id}/stage", operation_id="set_round_stage")
def set_round_stage(round_id: str, change: StageChange, conn: Db) -> RoundState:
    """Record that the improver is at work, after the first evaluations."""
    round_rules.require_stage(rounds.get(conn, round_id), "first_evaluations")
    rounds.set_stage(conn, round_id, change.stage)
    return state(conn, round_id)


@router.post("/runs/rounds/{round_id}/proposals/change", operation_id="propose_change")
def propose_change(round_id: str, proposed: NewChange, conn: Db) -> ProposalRef:
    """Record a proposed version, which then waits for a handler."""
    round_ = rounds.get(conn, round_id)
    round_rules.require_may_propose(round_, "change")
    rules.require_allowed(proposed.model, proposed.effort, allowed_models.allowed())
    number = proposals.add(
        conn, round_id, proposed, round_.base_version, "change_waiting"
    )
    return ProposalRef(number=number)


@router.post("/runs/rounds/{round_id}/proposals/recipe", operation_id="propose_recipe")
def propose_recipe(round_id: str, proposed: NewRecipe, conn: Db) -> ProposalRef:
    """Record a proposed recipe, which then waits for a handler."""
    round_rules.require_may_propose(rounds.get(conn, round_id), "recipe")
    latest = versions.all_recipes(conn)[0].version
    number = proposals.add(conn, round_id, proposed, latest, "recipe_waiting")
    return ProposalRef(number=number)


@router.post(
    "/runs/rounds/{round_id}/proposals/{number}/decision",
    operation_id="record_proposal_decision",
)
def record_proposal_decision(
    round_id: str, number: int, decision: ProposalDecision, conn: Db
) -> RoundState:
    """Record a handler's decision on the proposal a round waits on."""
    round_ = rounds.get(conn, round_id)
    proposal = proposals.get(conn, round_id, number)
    round_rules.require_waiting(round_, proposal)
    stage = round_rules.stage_after_decision(round_, proposal.kind, decision.approved)
    proposals.decide(conn, round_id, number, decision, stage)
    return state(conn, round_id)


@router.post("/runs/rounds/{round_id}/model-calls", operation_id="record_improver_call")
def record_improver_call(round_id: str, use: ModelUse, conn: Db) -> ModelUse:
    """Record what one of the improver's model calls used, even once stopped."""
    rounds.get(conn, round_id)
    rounds.add_model_call(conn, round_id, use)
    return use


def close(conn: Connection, round_id: str, finished: bool, reason: str) -> None:
    round_ = rounds.get(conn, round_id)
    round_rules.require_open(round_)
    rounds.close(
        conn,
        round_,
        "finished" if finished else "stopped",
        reason,
        round_rules.rollback_reason(round_),
    )


@router.post("/runs/rounds/{round_id}/finish", operation_id="finish_round")
def finish_round(round_id: str, ending: Ending, conn: Db) -> RoundState:
    """Finish a round, rolling back a version it didn't get to judge."""
    close(conn, round_id, True, ending.reason)
    return state(conn, round_id)


@router.post("/runs/rounds/{round_id}/stop", operation_id="stop_failed_round")
def stop_failed_round(round_id: str, ending: Ending, conn: Db) -> RoundState:
    """Stop a round whose work failed."""
    close(conn, round_id, False, ending.reason)
    return state(conn, round_id)


@router.post("/runs/rounds/stop-unfinished", operation_id="stop_unfinished_rounds")
def stop_unfinished_rounds(conn: Db) -> list[str]:
    """Stop any round a restart cut off. A round that waits for a handler stays."""
    cut_off = [r for r in rounds.all_rounds(conn) if round_rules.mid_work(r)]
    for round_ in cut_off:
        close(conn, round_.round_id, False, round_rules.RESTARTED)
    return [round_.round_id for round_ in cut_off]
