"""Evaluations from the agent's side: copies, held payouts and the answer key."""

import json

import pytest

from agent.dispatcher import Dispatcher
from agent.harness.handoff import Handled, Run
from agent.harness.locks import Locks
from agent.tests.routes import asked, tools_for, tools_on
from agent.tests.stubs import START, SameForEveryClaim
from agent.undercover.direct_route import DirectRoute
from backend.data import load_json
from backend.store import claims, runs


def dispatcher(backend, work) -> Dispatcher:
    return Dispatcher(backend, work, Locks(), report=lambda _: None)


def test_an_evaluation_works_copies_and_leaves_the_queue_alone(
    backend, db, make_claims, saver
):
    queue = backend.queue()
    agent = make_claims(SameForEveryClaim(payout="1500.00"))
    lines = dispatcher(backend, agent.pick_up).evaluate("evaluation", True, 5)
    assert len(lines) == 5
    assert all("payment waiting for sign-off" in line for line in lines)
    assert backend.queue() == queue
    run = runs.latest_run(db, "evaluation")
    assert run is not None
    assert (run.status, run.agents) == ("finished", 5)
    worked = runs.run_claims_of(db, run.run_id)
    assert [claim.status for claim in worked] == ["awaiting_sign_off"] * 5
    for claim in worked:
        thread = claims.claim_row(db, claim.claim_id)["thread_id"]
        saved = saver.get_tuple({"configurable": {"thread_id": thread}})
        assert saved is None, claim.claim_id


def test_a_copy_that_is_paid_keeps_its_record_of_the_work(
    backend, db, make_claims, saver
):
    agent = make_claims(SameForEveryClaim(payout="20.00"))
    dispatcher(backend, agent.pick_up).evaluate("held_out", True, 2)
    run = runs.latest_run(db, "evaluation")
    assert run is not None
    worked = runs.run_claims_of(db, run.run_id)
    assert [claim.status for claim in worked] == ["decided"] * 5
    thread = claims.claim_row(db, worked[0].claim_id)["thread_id"]
    assert saver.get_tuple({"configurable": {"thread_id": thread}}) is not None


def test_a_dispatch_never_lists_a_copy(backend):
    copies = backend.create_evaluation("evaluation", False, START).claim_ids
    seen: list[str] = []

    def note(claim_id: str, _run: Run) -> Handled:
        seen.append(claim_id)
        return Handled(claim_id)

    dispatcher(backend, note).dispatch(3)
    assert len(seen) == 26
    assert not set(seen) & set(copies)


def test_a_copy_holds_nothing_from_the_handlers_decisions(backend):
    copies = backend.create_evaluation("evaluation", False, START).claim_ids
    original = json.loads(tools_for(backend)["get_claim"].invoke({}))
    first = json.loads(tools_for(backend, copies[0])["get_claim"].invoke({}))
    assert {**first, "claim_id": "CLM-1001"} == original
    reasons = [decided["reason"] for decided in load_json("evals/decisions.json")]
    for copy in copies:
        text = tools_for(backend, copy)["get_claim"].invoke({})
        assert not any(reason in text for reason in reasons), copy


@pytest.mark.parametrize(
    "steer", ["../evaluations/{run}", "{copy}/evaluation", "..", "../evaluations"]
)
def test_a_claim_tool_cannot_be_steered_to_another_address(
    backend, context_layer, steer
):
    evaluation = backend.create_evaluation("evaluation", True, START)
    sneaky = steer.format(run=evaluation.run_id, copy=evaluation.claim_ids[0])
    tools = tools_on(DirectRoute(backend, context_layer), backend)
    # The model gives no id for the app, and the context layer reads files, so
    # anything it is steered with is only a name that no document has.
    for number in (9,):
        message = asked(tools["read_section"], document=sneaky, number=number)
        assert message.status == "error", sneaky
        assert "No document called" in message.text
        assert "handler" not in message.text
        assert evaluation.run_id not in message.text.replace(sneaky, "")
