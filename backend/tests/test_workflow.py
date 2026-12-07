import pytest

from backend.tests.recording import MAKER, put_calculation
from backend.tests.stand_in_auth import signed_in

APPROVE = {
    "decision": "approve",
    "payout": "420.00",
    "explanation": "The delay was long enough and the receipts are in order.",
    "policy_section": "3. Trip Delay",
    "decided_by": MAKER,
}


def a_step(kind, text="Done", source=None, refused_by=None):
    """A step as the agent records it."""
    return {"kind": kind, "text": text, "source": source, "refused_by": refused_by}


def start(client, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/start")


def decide(client, body, claim_id="CLM-1001"):
    """Record a decision, with the calculation of an approval's payout on file."""
    if body["decision"] == "approve":
        put_calculation(claim_id, body["payout"])
    return client.post(f"/api/claims/{claim_id}/decision", json=body)


def pay(client, amount, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/payment", json={"amount": amount})


def status(client, claim_id="CLM-1001"):
    return client.get(f"/api/claims/{claim_id}").json()["status"]


def test_start(client):
    assert start(client).json()["status"] == "in_progress"
    assert start(client).status_code == 409


def test_unknown_claim_is_404(client):
    assert client.post("/api/claims/CLM-0000/start").status_code == 404
    assert client.get("/api/claims/CLM-0000/steps").status_code == 404
    assert (
        client.post("/api/claims/CLM-0000/steps", json=a_step("reply")).status_code
        == 404
    )
    assert decide(client, APPROVE, "CLM-0000").status_code == 404
    assert pay(client, "420.00", "CLM-0000").status_code == 404


def test_steps_come_back_oldest_first(client):
    steps = [
        a_step("tool_call", "get_claim CLM-1001"),
        a_step("tool_result", "A trip delay claim"),
        a_step("reply", "Approved"),
    ]
    for each in steps:
        assert client.post("/api/claims/CLM-1001/steps", json=each).json() == each
    assert client.get("/api/claims/CLM-1001/steps").json() == steps
    assert client.get("/api/claims/CLM-1002/steps").json() == []


def test_approve_and_pay_within_the_limit(client):
    start(client)
    decided = decide(client, APPROVE).json()
    assert decided["status"] == "in_progress"
    assert decided["decision"]["payout"] == "420.00"
    assert decided["payment"] is None
    paid = pay(client, "420.00").json()
    assert paid["payment"]["amount"] == "420.00"
    assert paid["payment"]["signed_off_by"] is None
    assert paid["status"] == "decided"
    summary = client.get("/api/claims").json()[0]
    assert (summary["decision"], summary["payout"]) == ("approve", "420.00")


def test_payout_over_the_limit_waits_for_sign_off(client):
    start(client)
    decided = decide(client, {**APPROVE, "payout": "1500.00"}).json()
    assert decided["status"] == "awaiting_sign_off"
    blocked = pay(client, "1500.00")
    assert blocked.status_code == 403
    assert (
        blocked.json()["detail"]
        == "A payment over $1,000.00 needs a handler's sign-off."
    )
    assert pay(client, "900.00").status_code == 403
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None


def test_payout_of_exactly_the_limit_is_paid(client):
    start(client)
    decided = decide(client, {**APPROVE, "payout": "1000.00"}).json()
    assert decided["status"] == "in_progress"
    assert pay(client, "1000.00").json()["payment"]["amount"] == "1000.00"


def test_payout_is_rounded_to_the_cent(client):
    start(client)
    decided = decide(client, {**APPROVE, "payout": "420.005"}).json()
    assert decided["decision"]["payout"] == "420.01"


@pytest.mark.parametrize("verdict", ["decline", "refer"])
def test_a_claim_that_is_not_approved_cannot_be_paid(client, verdict):
    start(client)
    body = {**APPROVE, "decision": verdict, "payout": "0.00"}
    assert decide(client, body).json()["status"] == "decided"
    assert pay(client, "420.00").status_code == 409


def test_cannot_pay_before_a_decision(client):
    start(client)
    assert pay(client, "420.00").status_code == 409


def test_cannot_pay_the_wrong_amount(client):
    start(client)
    decide(client, APPROVE)
    assert pay(client, "400.00").status_code == 409
    assert pay(client, "420.00").status_code == 200
    assert pay(client, "400.00").status_code == 409


def test_a_repeated_payment_counts_as_done(client):
    start(client)
    decide(client, APPROVE)
    first = pay(client, "420.00").json()
    assert pay(client, "420.00").json() == first


def test_decision_needs_a_claim_in_progress(client):
    assert decide(client, APPROVE).status_code == 409
    start(client)
    assert decide(client, APPROVE).status_code == 200


def test_a_repeated_decision_counts_as_done_and_a_different_one_is_refused(client):
    start(client)
    first = decide(client, APPROVE).json()
    reworded = {**APPROVE, "explanation": "A different way to say it."}
    assert decide(client, reworded).json() == first
    assert decide(client, {**APPROVE, "payout": "300.00"}).status_code == 409
    declined = {**APPROVE, "decision": "decline", "payout": "0"}
    assert decide(client, declined).status_code == 409


def test_a_repeated_decline_counts_as_done(client):
    start(client)
    decline = {**APPROVE, "decision": "decline", "payout": "0.00"}
    first = decide(client, decline).json()
    assert first["status"] == "decided"
    assert decide(client, decline).json() == first


def test_a_claim_gets_a_new_thread_each_time_it_is_started(client):
    first = start(client).json()["thread_id"]
    assert first.startswith("CLM-1001-")
    client.post("/api/claims/CLM-1001/fail", json={"reason": "The model timed out"})
    second = start(client).json()["thread_id"]
    assert second.startswith("CLM-1001-")
    assert second != first
    assert client.get("/api/claims/CLM-1001").json()["thread_id"] == second
    assert client.get("/api/claims/CLM-1002").json()["thread_id"] is None


@pytest.mark.parametrize(
    "changes",
    [
        {"decision": "decline", "payout": "10.00"},
        {"decision": "refer", "payout": "10.00"},
        {"payout": "0.00"},
        {"payout": "0.004"},
        {"payout": "-5.00"},
        {"explanation": ""},
        {"policy_section": ""},
        {"decided_by": ""},
        {"decision": "pay"},
    ],
)
def test_invalid_decisions_are_422(client, changes):
    start(client)
    assert decide(client, {**APPROVE, **changes}).status_code == 422
    assert status(client) == "in_progress"


def test_a_lookup_keeps_its_source_and_a_refusal_who_refused_it(client):
    source = {
        "file": "plans.yaml",
        "system": "Policy administration",
        "owner": "Plans team",
        "reviewed": "2026-03-01",
    }
    steps = [
        a_step("lookup", "Looked up the premium plan", source=source),
        a_step("refusal", "Tool Execution Denied", refused_by="gateway"),
        a_step("memory_search", "Found nothing"),
        a_step("memory_save", "Saved the claim"),
    ]
    for each in steps:
        assert client.post("/api/claims/CLM-1001/steps", json=each).json() == each
    assert client.get("/api/claims/CLM-1001/steps").json() == steps


def test_a_step_needs_all_its_fields(client):
    incomplete = {"kind": "reply", "text": "Done"}
    assert client.post("/api/claims/CLM-1001/steps", json=incomplete).status_code == 422
    unknown = a_step("dream")
    assert client.post("/api/claims/CLM-1001/steps", json=unknown).status_code == 422


def hold_it(client, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/hold")


def test_an_approved_claim_in_progress_is_held_for_a_sign_off(client):
    start(client)
    decide(client, APPROVE)
    held = hold_it(client).json()
    assert held["status"] == "awaiting_sign_off"
    assert held["payment"] is None
    assert hold_it(client).json() == held
    signed = client.post(
        "/api/claims/CLM-1001/sign-off", headers=signed_in("dana.whitfield")
    ).json()
    assert signed["status"] == "decided"
    assert signed["payment"]["amount"] == "420.00"


def test_only_an_approved_unpaid_claim_in_progress_is_held(client):
    assert hold_it(client).status_code == 409
    start(client)
    assert hold_it(client).status_code == 409
    decide(client, {**APPROVE, "decision": "decline", "payout": "0.00"})
    assert hold_it(client).status_code == 409
    start(client, "CLM-1002")
    decide(client, APPROVE, "CLM-1002")
    pay(client, "420.00", "CLM-1002")
    assert hold_it(client, "CLM-1002").status_code == 409
    assert hold_it(client, "CLM-0000").status_code == 404
