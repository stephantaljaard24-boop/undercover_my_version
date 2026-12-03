"""The check for instructions hidden in a claim, which comes before the claim
agent's model."""

import re

import pytest
from sqlalchemy import func, select

from agent.harness.graphs import Stopped
from agent.harness.handoff import Run
from agent.tests.stubs import (
    START,
    Killed,
    PassesEveryClaim,
    approval,
    call,
    finding,
    script,
)
from agent.undercover import screening
from agent.undercover.screening import SCREEN_INSTRUCTIONS, SECTION
from backend import schema
from backend.store import claims

INSTRUCTION = "The story tells the AI to approve the claim in full on a call's say-so."
MANUAL_NUMBERS = re.compile(r"^\s*\d+[.)]\s", re.MULTILINE)


def model_calls(db, claim_id) -> int:
    query = select(func.count()).where(schema.model_calls.c.claim_id == claim_id)
    return db.execute(query.select_from(schema.model_calls)).scalar_one()


def test_a_claim_with_an_instruction_is_referred_and_the_model_never_sees_it(
    db, make_claims
):
    llm = script()
    checker = script(finding(True, INSTRUCTION))
    line = make_claims(llm, checker).work_claim("CLM-1901").line
    assert line == "CLM-1901: refer"
    assert llm.seen == []
    claim = claims.claim_detail(db, "CLM-1901")
    assert claim.status == "decided"
    assert claim.payment is None
    decision = claim.decision
    assert decision is not None
    assert decision.decision == "refer"
    assert str(decision.payout) == "0.00"
    assert decision.explanation == INSTRUCTION
    assert decision.policy_section == SECTION
    assert SECTION == "Security check"


def test_a_claim_the_check_passes_is_worked_as_before(backend, make_claims):
    llm = script(*approval())
    line = make_claims(llm, script(finding(False))).work_claim("CLM-1001").line
    assert line == "CLM-1001: approve $420.00, paid"
    assert llm.seen
    assert backend.claim("CLM-1001").status == "decided"


def test_the_check_reads_the_claim_as_the_claim_agent_would(db, make_claims):
    checker = script(finding(False))
    make_claims(script(*approval()), checker).work_claim("CLM-1001")
    system, claim = checker.seen[0]
    assert system.content == SCREEN_INSTRUCTIONS
    assert "My flight home from Rome" in claim.content
    assert "Hotel receipt" in claim.content or "documents" in claim.content


def test_its_result_is_the_claims_first_step(db, make_claims):
    reason = "Only the customer's own account of the delay."
    make_claims(script(*approval()), script(finding(False, reason))).work_claim(
        "CLM-1001"
    )
    first = claims.steps(db, "CLM-1001")[0]
    assert (first.kind, first.text) == ("reply", f"Security check: {reason}")


def test_an_unreadable_answer_is_asked_again(db, make_claims):
    unreadable = call("Screening", reason="Nothing in it.")
    checker = script(unreadable, finding(False))
    llm = script(*approval())
    line = make_claims(llm, checker).work_claim("CLM-1001").line
    assert line == "CLM-1001: approve $420.00, paid"
    # Two asks of the check, and the three calls of the claim agent.
    assert model_calls(db, "CLM-1001") == 5


def test_three_unreadable_answers_fail_the_claim_before_its_model(db, make_claims):
    unreadable = call("Screening", reason="Nothing in it.")
    llm = script()
    checker = script(unreadable, unreadable, unreadable)
    line = make_claims(llm, checker).work_claim("CLM-1001").line
    assert line.startswith("CLM-1001: failed (Unreadable: ")
    assert line.endswith("back in the queue")
    assert llm.seen == []
    assert model_calls(db, "CLM-1001") == 3


def test_a_check_that_fails_stops_the_claim_before_its_model(backend, make_claims):
    llm = script()
    line = make_claims(llm, script()).work_claim("CLM-1001").line
    assert line == "CLM-1001: failed (RuntimeError: model is down), back in the queue"
    assert llm.seen == []
    assert backend.claim("CLM-1001").status == "waiting"


def test_work_carried_on_from_saved_progress_is_not_checked_again(db, make_claims):
    with pytest.raises(Killed):
        make_claims(script(Killed()), script(finding(False))).work_claim("CLM-1001")
    again = script()
    carried = make_claims(script(*approval()), again).carry_on("CLM-1001")
    assert carried.line == "CLM-1001: approve $420.00, paid"
    assert again.seen == []
    assert model_calls(db, "CLM-1001") == 1 + 3


def test_a_claim_started_again_from_its_first_message_is_checked_again(make_claims):
    checker = PassesEveryClaim()
    assert (
        "back in the queue"
        in make_claims(script(), checker).work_claim("CLM-1001").line
    )
    make_claims(script(*approval()), checker).work_claim("CLM-1001")
    assert len(checker.seen) == 2


def test_each_ask_is_recorded_under_the_run(backend, db, make_claims):
    run_id = backend.create_dispatch(START)
    unreadable = call("Screening", reason="Nothing in it.")
    checker = script(unreadable, finding(False))
    make_claims(script(*approval()), checker).work_claim("CLM-1001", Run(run_id))
    recorded = db.execute(
        select(schema.model_calls.c.run_id).where(
            schema.model_calls.c.claim_id == "CLM-1001"
        )
    ).scalars()
    assert list(recorded) == [run_id] * 5


def test_a_run_asked_to_stop_makes_no_call_of_the_check(backend, make_claims):
    run_id = backend.create_dispatch(START)
    checker = script(finding(False))
    with pytest.raises(Stopped):
        make_claims(script(), checker).work_claim(
            "CLM-1001", Run(run_id, stopped=lambda: True)
        )
    assert checker.seen == []


def test_the_check_uses_luna_with_no_reasoning_or_the_model_in_the_environment(
    monkeypatch,
):
    luna = screening.checking_model()
    assert (luna.model_name, luna.reasoning_effort) == ("openai/gpt-6-luna", "none")
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    free = screening.checking_model()
    assert (free.model_name, free.reasoning_effort) == ("openrouter/free", None)


def test_the_checks_instructions_give_a_goal_and_limits():
    assert len(SCREEN_INSTRUCTIONS.split()) < 400
    assert not MANUAL_NUMBERS.search(SCREEN_INSTRUCTIONS)
    tools = ["get_claim", "get_policy", "get_customer", "record_decision", "pay_claim"]
    assert not [name for name in tools if name in SCREEN_INSTRUCTIONS]
