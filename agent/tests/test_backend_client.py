from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from agent.harness.model import Usage
from agent.tests.stubs import START, backend_over, recording
from agent.undercover.backend import Backend, Refused
from agent.undercover.backend_connection import KEY_VARIABLE
from agent.undercover.improver_backend import ImproverBackend
from agent.undercover.records import NewDecision
from backend.main import app
from backend.store import claims, runs
from backend.tests.agents_key import AGENT_KEY


def test_it_asks_for_claims(backend):
    assert backend.claim("CLM-1001").status == "waiting"
    assert "My flight home from Rome" in backend.claim_text("CLM-1001")
    queue = backend.queue()
    assert len(queue) == 26
    assert (queue[0].claim_id, queue[0].status) == ("CLM-1001", "waiting")
    assert queue[0].submitted_on == "2026-06-24"


def test_it_records_a_decision_and_a_payment(backend):
    backend.start_claim("CLM-1001")
    decision = NewDecision(
        decision="approve",
        payout="420.00",
        explanation="Covered.",
        policy_section="3.",
        decided_by="UnderCover Agent, version 1",
    )
    claim = backend.record_decision("CLM-1001", decision)
    assert claim.status == "in_progress"
    assert claim.decision is not None
    assert claim.decision.payout == "420.00"
    paid = backend.pay("CLM-1001", "420.00")
    assert paid.payment is not None
    assert paid.status == "decided"


def test_a_record_the_backend_refuses_is_read_as_plain_text(backend):
    backend.start_claim("CLM-1001")
    decision = NewDecision(
        decision="decline",
        payout="0.00",
        explanation=" ",
        policy_section="3.",
        decided_by="UnderCover Agent, version 1",
    )
    with pytest.raises(Refused) as refused:
        backend.record_decision("CLM-1001", decision)
    assert refused.value.status_code == 422
    assert refused.value.reason == (
        "Claims manual section 14: a decision record needs a reason in plain language"
    )


def test_it_records_a_failure_and_a_step(backend, db):
    backend.start_claim("CLM-1001")
    backend.add_step("CLM-1001", "reply", "Hello.")
    assert backend.fail_claim("CLM-1001", "broke").status == "waiting"
    assert [s.kind for s in claims.steps(db, "CLM-1001")] == ["reply", "error"]


def test_it_reads_the_policy_the_customer_and_the_configuration(backend):
    assert "premium" in backend.policy_text("POL-2001")
    assert "CLM-0412" in backend.customer_text("CUS-3001")
    current = backend.configuration(None)
    assert (current.version, current.effort) == (1, "low")
    assert "UnderCover Agent" in current.instructions
    assert "9. Repeat claims" in current.instructions


def test_it_records_a_run(backend, db):
    run_id = backend.create_dispatch(START)
    assert backend.configuration(run_id) == backend.configuration(None)
    backend.set_run_claims(run_id, ["CLM-1003", "CLM-1001"])
    claimed = [claim.claim_id for claim in runs.run_claims_of(db, run_id)]
    assert claimed == ["CLM-1003", "CLM-1001"]
    backend.finish_run(run_id)
    db.rollback()
    assert runs.run(db, run_id).status == "finished"
    stopped = backend.create_dispatch(START)
    backend.stop_running_runs()
    db.rollback()
    assert runs.run(db, stopped).status == "stopped"


def test_a_refusal_is_one_error_with_the_reason(backend):
    with pytest.raises(Refused) as caught:
        backend.claim("CLM-0000")
    assert caught.value.status_code == 404
    assert caught.value.reason == "CLM-0000 not found"
    assert str(caught.value) == "Refused (404): CLM-0000 not found"
    with pytest.raises(Refused, match="409"):
        backend.fail_claim("CLM-1001", "not started")


def test_a_failure_of_the_backend_raises(client):
    class Failing(TestClient):
        def request(self, *args, **kwargs):
            response = super().request(*args, **kwargs)
            response.status_code = 500
            return response

    with pytest.raises(Exception, match="500"):
        backend_over(Failing(app)).claim("CLM-1001")


def test_it_connects_to_the_address_in_the_environment(monkeypatch):
    monkeypatch.setenv("UNDERCOVER_API", "http://example.test:9")
    with Backend.connect() as backend:
        assert str(backend.client.base_url).startswith("http://example.test:9")
    monkeypatch.delenv("UNDERCOVER_API")
    with Backend.connect() as backend:
        assert str(backend.client.base_url).startswith("http://127.0.0.1:8000")
        assert backend.client.timeout.read == 90


def test_the_backend_serves_the_agent_by_its_key_alone(anonymous):
    assert len(backend_over(anonymous).queue()) == 26


def test_every_request_of_both_clients_carries_the_key():
    backend, claim_keys = recording(Backend)
    improver, round_keys = recording(ImproverBackend)
    backend.queue()
    backend.stop_running_runs()
    backend.is_up()
    improver.stop_unfinished()
    improver.record_improver_call("round-1", Usage(1, 2, Decimal("0.01")))
    assert claim_keys == [AGENT_KEY] * 3
    assert round_keys == [AGENT_KEY] * 2


def test_a_key_set_after_the_client_was_built_is_sent(monkeypatch):
    monkeypatch.delenv(KEY_VARIABLE)
    backend, keys = recording(Backend)
    backend.queue()
    monkeypatch.setenv(KEY_VARIABLE, "a-key-from-a-late-dotenv")
    backend.queue()
    assert keys == [None, "a-key-from-a-late-dotenv"]
