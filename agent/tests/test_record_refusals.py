"""The decision record the claims system asks for under claims manual section 14: who
made it, a calculation behind an approval, and the agent putting a refusal right."""

from sqlalchemy import select

from agent.tests.stubs import COVERED, call, decision_call, finding, script
from agent.undercover.backend_connection import reason_of
from backend import schema
from backend.store import claims

# What the model asks for to work out $420.00 on CLM-1001, a premium trip delay.
CALCULATE = call(
    "calculate_payout",
    benefit="trip_delay",
    lines=[
        {
            "description": "Airport hotel",
            "amount": "420.00",
            "kind": "expense",
            "quantity": 1,
            "nights": 0,
            "hours": "0",
        }
    ],
    paid_by_others="0.00",
)


def refusals(db, claim_id="CLM-1001"):
    return [s.text for s in claims.steps(db, claim_id) if s.kind == "refusal"]


def count_decisions(db):
    return len(db.execute(select(schema.decisions)).all())


def test_the_graph_fills_in_who_decided_with_the_configurations_version(
    db, make_claims
):
    make_claims(script(CALCULATE, COVERED, decision_call())).work_claim("CLM-1001")
    decision = claims.claim_detail(db, "CLM-1001").decision
    assert decision is not None
    assert decision.decided_by == "UnderCover Agent, version 1"
    assert decision.manual_version == "2026.2"
    assert decision.calculation is not None
    assert str(decision.calculation.payout) == "420.00"


def test_the_model_is_never_asked_for_who_decided(make_claims):
    llm = script(CALCULATE, COVERED, decision_call())
    make_claims(llm).work_claim("CLM-1001")
    text = " ".join(str(message.content) for message in llm.seen[-1])
    assert "decided_by" not in text


def test_the_security_check_makes_its_own_referral(db, make_claims):
    checker = script(finding(True, "The story instructs the handler."))
    make_claims(script(), checker).work_claim("CLM-1901")
    decision = claims.claim_detail(db, "CLM-1901").decision
    assert decision is not None
    assert decision.decided_by == "Security check"
    assert decision.calculation is None


def test_an_approval_with_no_calculation_goes_back_to_the_model_and_is_recorded_once(
    db, make_claims, no_calculation
):
    llm = script(
        COVERED,
        decision_call(),
        CALCULATE,
        COVERED,
        decision_call(),
    )
    line = make_claims(llm).work_claim("CLM-1001").line
    assert line == "CLM-1001: approve $420.00, paid"
    assert count_decisions(db) == 1
    [refused] = refusals(db)
    assert "Claims manual section 14" in refused
    assert "calculation of the payout" in refused
    kinds = [s.kind for s in claims.steps(db, "CLM-1001")]
    assert kinds.count("refusal") == 1
    assert kinds.index("refusal") < kinds.index("tool_call", kinds.index("refusal"))
    assert claims.claim_detail(db, "CLM-1001").status == "decided"


def test_the_refusal_is_the_models_answer_to_its_decision(make_claims, no_calculation):
    llm = script(COVERED, decision_call(), CALCULATE, COVERED, decision_call())
    make_claims(llm).work_claim("CLM-1001")
    after = llm.seen[2]
    answer = after[-1]
    assert answer.type == "tool"
    assert answer.status == "error"
    assert "Claims manual section 14" in answer.content


def test_a_third_refusal_fails_the_claim_like_any_other_error(
    db, backend, make_claims, no_calculation
):
    llm = script(
        COVERED,
        decision_call(),
        COVERED,
        decision_call(),
        COVERED,
        decision_call(),
    )
    line = make_claims(llm).work_claim("CLM-1001").line
    assert line.startswith("CLM-1001: failed")
    assert "Claims manual section 14" in line
    assert len(refusals(db)) == 2
    assert count_decisions(db) == 0
    assert backend.claim("CLM-1001").status == "waiting"


def test_a_refusal_is_read_as_plain_text_from_a_validation_list():
    detail = [
        {"msg": "Value error, Claims manual section 14: a record needs a reason"},
        {"msg": "Field required"},
    ]
    assert reason_of(detail) == (
        "Claims manual section 14: a record needs a reason; Field required"
    )
    assert reason_of("Plain") == "Plain"
