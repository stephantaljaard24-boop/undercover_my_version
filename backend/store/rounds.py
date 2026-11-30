"""The queries for rounds of improvement: their records, evaluations and costs."""

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import Connection, Executable, RowMapping, insert, select, update

from backend.round_models import (
    Judged,
    ModelUse,
    OpeningRound,
    Round,
    RoundEvaluation,
    RoundSettings,
    Stage,
)
from backend.run_models import Scores
from backend.schema import (
    grades,
    improver_calls,
    model_calls,
    rounds,
    run_claims,
    runs,
    versions,
)
from backend.store.statements import found, one, write

ENDED = ("finished", "stopped")


def now() -> str:
    return datetime.now(UTC).isoformat()


def round_of(row: RowMapping) -> Round:
    values = dict(row)
    values["settings"] = RoundSettings.model_validate_json(values["settings"])
    for scores in ("before", "after"):
        text = values[scores]
        values[scores] = Scores.model_validate_json(text) if text else None
    return Round.model_validate(values)


def get(conn: Connection, round_id: str) -> Round:
    """A round, or a 404."""
    query = select(rounds).where(rounds.c.round_id == round_id)
    return round_of(found(one(conn, query), round_id))


def all_rounds(conn: Connection) -> list[Round]:
    """Every round, newest first."""
    query = select(rounds).order_by(rounds.c.number.desc())
    return [round_of(row) for row in conn.execute(query).mappings()]


def open_round(conn: Connection) -> Round | None:
    query = select(rounds).where(rounds.c.stage.not_in(ENDED))
    row = one(conn, query.limit(1))
    return round_of(row) if row else None


def create(conn: Connection, opening: OpeningRound) -> None:
    """Record a new round, which starts with the first evaluations."""
    values = opening.model_dump(exclude={"settings"})
    write(
        conn,
        insert(rounds).values(
            **values,
            settings=opening.settings.model_dump_json(),
            stage="first_evaluations",
            started_at=now(),
        ),
    )


def change(round_id: str, **values: object) -> Executable:
    return update(rounds).where(rounds.c.round_id == round_id).values(**values)


def set_stage(conn: Connection, round_id: str, stage: Stage) -> None:
    write(conn, change(round_id, stage=stage))


def verdict_statements(round_: Round, judged: Judged) -> list[Executable]:
    """Keep or roll back the tried version, and record why on the round."""
    before, after = judged.held_out_before, judged.held_out_after
    tried = versions.c.version == round_.tried_version
    return [
        update(versions).where(tried).values(kept=judged.kept),
        change(
            round_.round_id,
            kept=judged.kept,
            why=judged.why,
            before=before.model_dump_json() if before else None,
            after=after.model_dump_json() if after else None,
        ),
    ]


def record_verdict(conn: Connection, round_: Round, judged: Judged) -> None:
    """Record the verdict on the tried version, which the round has now reached."""
    statements = verdict_statements(round_, judged)
    write(conn, *statements, change(round_.round_id, stage="verdict"))


def rolled_back(why: str) -> Judged:
    """The verdict on a version that was never compared."""
    return Judged(kept=False, why=why, held_out_before=None, held_out_after=None)


def close(
    conn: Connection, round_: Round, stage: Stage, ending: str, rollback: str | None
) -> None:
    """End a round: stop its running evaluations and, if a version is still
    untried, roll it back."""
    running = (runs.c.round_id == round_.round_id) & (runs.c.status == "running")
    statements = [
        change(round_.round_id, stage=stage, finished_at=now(), ending=ending),
        update(runs).where(running).values(status="stopped"),
    ]
    if rollback:
        statements += verdict_statements(round_, rolled_back(rollback))
    write(conn, *statements)


def add_model_call(conn: Connection, round_id: str, use: ModelUse) -> None:
    values = {**use.model_dump(mode="json"), "round_id": round_id}
    write(conn, insert(improver_calls).values(**values))


def spent(conn: Connection, round_id: str) -> Decimal:
    """What a round has cost: the improver's calls, and its evaluations' model
    calls and grades."""
    own = select(improver_calls.c.cost).where(improver_calls.c.round_id == round_id)
    of_round = select(runs.c.run_id).where(runs.c.round_id == round_id)
    claims = select(model_calls.c.cost).where(model_calls.c.run_id.in_(of_round))
    judged = select(grades.c.cost).where(grades.c.run_id.in_(of_round))
    return sum(
        (Decimal(cost) for q in (own, claims, judged) for cost in conn.scalars(q)),
        Decimal(0),
    )


def evaluations(conn: Connection, round_id: str) -> list[RoundEvaluation]:
    """A round's evaluations, oldest first."""
    query = select(runs).where(runs.c.round_id == round_id).order_by(runs.c.number)
    return [RoundEvaluation(**row) for row in conn.execute(query).mappings()]


def whole_evaluations(conn: Connection, version: int) -> list[RoundEvaluation]:
    """The whole-set evaluations that any round ran on a version, oldest first."""
    query = select(runs).where(
        runs.c.round_id.is_not(None),
        runs.c.version == version,
        runs.c.tiny.is_(False),
    )
    rows = conn.execute(query.order_by(runs.c.number)).mappings()
    return [RoundEvaluation(**row) for row in rows]


def highest_costs(conn: Connection) -> dict[str, Decimal]:
    """For each model, the highest average cost per claim of any finished run."""
    finished = select(runs.c.run_id, runs.c.model).where(runs.c.status == "finished")
    models = {row.run_id: row.model for row in conn.execute(finished)}
    claims: defaultdict[str, int] = defaultdict(int)
    for run_id in conn.scalars(select(run_claims.c.run_id)):
        claims[run_id] += 1
    costs: defaultdict[str, Decimal] = defaultdict(Decimal)
    for row in conn.execute(select(model_calls.c.run_id, model_calls.c.cost)):
        if row.run_id in models:
            costs[row.run_id] += Decimal(row.cost)
    highest: dict[str, Decimal] = {}
    for run_id, cost in costs.items():
        per_claim = cost / claims[run_id] if claims[run_id] else cost
        model = models[run_id]
        highest[model] = max(per_claim, highest.get(model, per_claim))
    return highest
