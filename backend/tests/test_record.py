"""The decision record claims manual section 14 asks for."""

from datetime import UTC, datetime, timedelta

import pytest

from backend import db
from backend.store import calculations, claims
from backend.tests.recording import MAKER, put_calculation
from backend.tests.stand_in_auth import signed_in
from backend.tests.test_workflow import APPROVE, decide, pay, start

SECTION_14 = "Claims manual section 14"
LINES = [{"description": "Hotel", "amount": "420.00", "kind": "expense"}]


def calculate(client, claim_id="CLM-1001", amount="420.00"):
    line = {**LINES[0], "amount": amount, "quantity": 1, "nights": 0, "hours": 0}
    body = {"benefit": "trip_delay", "lines": [line], "paid_by_others": "0.00"}
    return client.post(f"/api/claims/{claim_id}/payout-calculation", json=body)


def post(client, body, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/decision", json=body)


def refusal(response) -> str:
    assert response.status_code == 422
    detail = response.json()["detail"]
    return detail if isinstance(detail, str) else " ".join(d["msg"] for d in detail)


@pytest.mark.parametrize(
    ("changes", "needs"),
    [
        ({"explanation": "  "}, "a reason in plain language"),
        ({"policy_section": ""}, "the section relied on"),
        ({"decided_by": ""}, "who or what made the decision"),
        ({"decided_by": "   "}, "who or what made the decision"),
        ({"payout": "0.00"}, "a payout above zero for an approval"),
        (
            {"decision": "decline", "payout": "10.00"},
            "a payout of zero for a decline or referral",
        ),
        (
            {"decision": "refer", "payout": "10.00"},
            "a payout of zero for a decline or referral",
        ),
    ],
)
def test_a_record_that_lacks_something_names_section_14_and_what(
    client, changes, needs
):
    start(client)
    message = refusal(post(client, {**APPROVE, **changes}))
    assert SECTION_14 in message
    assert needs in message


def test_the_requests_own_checks_give_every_claim_the_same_answer(client):
    messages = set()
    for claim_id in ("CLM-1001", "CLM-1002", "CLM-0000"):
        messages.add(refusal(post(client, {**APPROVE, "explanation": ""}, claim_id)))
    assert len(messages) == 1


def test_an_approval_with_no_calculation_is_refused_and_says_so(client):
    start(client)
    message = refusal(post(client, APPROVE))
    assert SECTION_14 in message
    assert "calculation of the payout" in message
    assert client.get("/api/claims/CLM-1001").json()["decision"] is None


def test_a_payout_that_differs_from_the_calculation_is_refused(client):
    start(client)
    assert calculate(client, amount="300.00").status_code == 200
    message = refusal(post(client, APPROVE))
    assert SECTION_14 in message
    assert "$300.00" in message
    assert "$420.00" in message


def test_a_calculation_of_an_earlier_attempt_does_not_count(client):
    start(client)
    assert calculate(client).status_code == 200
    client.post("/api/claims/CLM-1001/fail", json={"reason": "A made-up timeout"})
    start(client)
    assert SECTION_14 in refusal(post(client, APPROVE))
    assert calculate(client).status_code == 200
    assert post(client, APPROVE).status_code == 200


def test_a_calculation_is_kept_for_the_attempt_in_place_of_an_earlier_one(client):
    start(client)
    calculate(client, amount="300.00")
    calculate(client, amount="420.00")
    with db.engine().connect() as conn:
        thread_id = claims.claim_row(conn, "CLM-1001")["thread_id"]
        kept = calculations.latest(conn, "CLM-1001", thread_id)
        nothing = calculations.latest(conn, "CLM-1001", "CLM-1001-other")
    assert kept is not None
    assert str(kept.payout) == "420.00"
    assert nothing is None


def test_a_calculation_on_a_claim_not_started_is_not_kept(client):
    assert calculate(client).status_code == 200
    with db.engine().connect() as conn:
        assert calculations.latest(conn, "CLM-1001", None) is None


def test_a_complete_approval_holds_the_calculation_maker_time_and_manual(client):
    start(client)
    calculate(client)
    before = datetime.now(UTC) - timedelta(seconds=5)
    record = post(client, APPROVE).json()["decision"]
    assert record["decided_by"] == MAKER
    assert record["manual_version"] == "2026.2"
    assert datetime.fromisoformat(record["decided_at"]) > before
    assert record["calculation"] == {
        "lines": [{"step": "Hotel", "amount": "420.00"}],
        "payout": "420.00",
    }
    assert record["payout"] == "420.00"


@pytest.mark.parametrize("verdict", ["decline", "refer"])
def test_a_decline_and_a_referral_have_no_calculation(client, verdict):
    start(client)
    put_calculation("CLM-1001", "420.00")
    body = {**APPROVE, "decision": verdict, "payout": "0.00"}
    record = post(client, body).json()["decision"]
    assert record["calculation"] is None
    assert record["decided_by"] == MAKER


def test_the_security_checks_referral_is_its_own_maker_and_passes(client):
    start(client)
    body = {
        **APPROVE,
        "decision": "refer",
        "payout": "0.00",
        "decided_by": "Security check",
    }
    record = post(client, body).json()["decision"]
    assert (record["decided_by"], record["calculation"]) == ("Security check", None)


def test_a_sign_off_adds_to_the_record_and_the_same_decision_again_is_done(client):
    start(client)
    body = {**APPROVE, "payout": "1500.00"}
    put_calculation("CLM-1001", "1500.00")
    first = post(client, body).json()
    assert first["status"] == "awaiting_sign_off"
    assert post(client, body).json() == first
    signed = client.post("/api/claims/CLM-1001/sign-off", headers=signed_in()).json()
    assert signed["sign_off"]["signed_off_by"]
    assert signed["decision"] == first["decision"]
    assert signed["payment"]["amount"] == "1500.00"


def test_the_record_is_what_the_claim_page_reads_back(client):
    start(client)
    decide(client, APPROVE)
    assert pay(client, "420.00").status_code == 200
    claim = client.get("/api/claims/CLM-1001", headers=signed_in()).json()
    assert claim["decision"]["calculation"]["payout"] == "420.00"
    assert isinstance(claim["decision"]["calculation"]["lines"][0], dict)
