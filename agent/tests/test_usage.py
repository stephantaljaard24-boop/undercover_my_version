"""What the claim agent records about its work: model calls and working time."""

from decimal import Decimal

import pytest
from langchain_core.messages import AIMessage
from sqlalchemy import select

from agent.harness import timing
from agent.tests.stubs import approval, call, decision_call, script, sign_off
from backend import schema

HOUR = 3_600_000


def priced(reply: AIMessage, cost: float) -> AIMessage:
    """The reply as OpenRouter sends it, with what the call used."""
    used = {"prompt_tokens": 1000, "completion_tokens": 50, "cost": cost}
    return reply.model_copy(update={"response_metadata": {"token_usage": used}})


def rows(db, table):
    query = select(table).order_by(table.c.id)
    return [dict(row) for row in db.execute(query).mappings()]


class Clock:
    """A clock that moves on a second each time it is read."""

    def __init__(self):
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1
        return self.now


@pytest.fixture
def clock(monkeypatch) -> Clock:
    fake = Clock()
    monkeypatch.setattr(timing, "clock", fake)
    return fake


def test_both_model_nodes_record_each_call_even_a_decision_that_fails(db, make_claims):
    replies = [
        priced(call("get_claim", claim_id="CLM-1001"), 0.00043238),
        priced(AIMessage(content="The delay is covered."), 0.0001),
        priced(decision_call(payout="$420"), 0.0002),
        priced(decision_call(), 0.0003),
    ]
    make_claims(script(*replies)).work_claim("CLM-1001")
    calls = rows(db, schema.model_calls)
    assert [c["cost"] for c in calls] == ["0.00043238", "0.0001", "0.0002", "0.0003"]
    assert {(c["input_tokens"], c["output_tokens"]) for c in calls} == {(1000, 50)}
    assert {(c["claim_id"], c["run_id"]) for c in calls} == {("CLM-1001", None)}
    assert sum(Decimal(c["cost"]) for c in calls) == Decimal("0.00103238")


def test_a_wait_for_a_sign_off_is_not_working_time(db, make_claims, clock):
    agent = make_claims(script(*approval("CLM-1003", payout="1500.00")))
    agent.work_claim("CLM-1003")
    clock.now += 3600
    sign_off("CLM-1003")
    agent.carry_on("CLM-1003")
    stretches = [row["milliseconds"] for row in rows(db, schema.work_times)]
    assert len(stretches) == 2
    assert all(0 < stretch < HOUR for stretch in stretches)


def test_a_failed_attempt_records_its_calls_and_its_time(backend, db, make_claims):
    llm = script(priced(call("get_claim", claim_id="CLM-1001"), 0.0004))
    make_claims(llm).work_claim("CLM-1001")
    assert backend.claim("CLM-1001").status == "waiting"
    assert [c["cost"] for c in rows(db, schema.model_calls)] == ["0.0004"]
    assert len(rows(db, schema.work_times)) == 1
