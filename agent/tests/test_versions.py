"""A run records the version of the configuration it uses, and its claim agents
are built from that version."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import insert

from agent.dispatcher import Dispatcher
from agent.harness.locks import Locks
from agent.harness.model import ModelChoice
from agent.tests.stubs import SameForEveryClaim, leave_only
from agent.undercover import claim_agent
from backend import schema
from backend.store import runs

SECOND = "Decide the claim as the second version of these instructions says."
GEMINI = "google/gemini-3.5-flash-lite"


@pytest.fixture
def second_version(db):
    """A kept version 2, as a round of improvement leaves one."""
    db.execute(
        insert(schema.versions).values(
            instructions=SECOND,
            model=GEMINI,
            effort="minimal",
            kept=True,
            reason="A made-up change.",
            created_at=datetime.now(UTC).isoformat(),
            based_on=1,
        )
    )
    db.commit()


@pytest.fixture
def built(monkeypatch) -> list[tuple[ModelChoice, SameForEveryClaim]]:
    """Each model the claim agent builds, with the stub that stands in for it."""
    models: list[tuple[ModelChoice, SameForEveryClaim]] = []

    def build(choice: ModelChoice) -> SameForEveryClaim:
        stub = SameForEveryClaim(payout="20.00")
        models.append((choice, stub))
        return stub

    monkeypatch.delenv("MODEL_NAME", raising=False)
    monkeypatch.setattr(claim_agent, "chat_model", build)
    return models


def run_once(backend, make_claims, kind: str) -> None:
    dispatcher = Dispatcher(backend, make_claims().pick_up, Locks(), lambda _: None)
    if kind == "dispatch":
        leave_only("CLM-1001")
        dispatcher.dispatch(1)
    else:
        dispatcher.evaluate("evaluation", True, 2)


@pytest.mark.usefixtures("second_version")
@pytest.mark.parametrize("kind", ["dispatch", "evaluation"])
def test_a_run_uses_the_current_version(backend, db, make_claims, built, kind):
    run_once(backend, make_claims, kind)
    run = runs.latest_run(db, kind)
    assert run is not None
    assert (run.version, run.model, run.effort) == (2, GEMINI, "minimal")
    assert {choice for choice, _ in built} == {ModelChoice(GEMINI, "minimal")}
    system = [messages[0].content for _, stub in built for messages in stub.seen]
    assert all(text.startswith(SECOND) for text in system)
    assert len(set(system)) == 1


def test_the_claim_agent_is_told_what_the_version_says(backend, make_claims, built):
    run_once(backend, make_claims, "dispatch")
    choice, stub = built[0]
    assert choice == ModelChoice("openai/gpt-6-luna", "low")
    first = backend.configuration(None)
    assert first.version == 1
    assert stub.seen[0][0].content == first.instructions


def test_a_free_model_is_recorded_at_the_default_effort(
    backend, db, make_claims, built, monkeypatch
):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    run_once(backend, make_claims, "dispatch")
    run = runs.latest_run(db, "dispatch")
    assert run is not None
    recorded = (run.version, run.model, run.effort)
    assert recorded == (1, "openrouter/free", "default")
    assert built[0][0] == ModelChoice("openrouter/free", "default")


def test_a_claim_outside_a_run_uses_the_current_version(
    backend, make_claims, second_version, built
):
    make_claims().pick_up("CLM-1001")
    assert built[0][0] == ModelChoice(GEMINI, "minimal")
    assert built[0][1].seen[0][0].content.startswith(SECOND)
