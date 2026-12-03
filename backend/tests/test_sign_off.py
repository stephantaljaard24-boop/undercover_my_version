import httpx
import pytest

from backend import agent_service, db
from backend.agent_service import notify_signed_off
from backend.store import claims
from backend.tests.stand_in_auth import signed_in
from backend.tests.test_workflow import APPROVE, decide, pay, start, status

OVER_THE_LIMIT = {**APPROVE, "payout": "1500.00"}


def sign_off(client, name="dana.whitfield", claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/sign-off", headers=signed_in(name))


def hold(client, claim_id="CLM-1001"):
    """Put a claim at the point where it waits for a handler."""
    start(client, claim_id)
    decide(client, OVER_THE_LIMIT, claim_id)


def test_a_sign_off_pays_the_claim_and_tells_the_agent(client, notified):
    hold(client)
    assert status(client) == "awaiting_sign_off"
    assert pay(client, "1500.00").status_code == 403
    signed = sign_off(client).json()
    assert signed["status"] == "decided"
    assert signed["sign_off"]["handler_id"] == "HND-01"
    assert signed["sign_off"]["signed_off_by"] == "Dana Whitfield"
    assert signed["sign_off"]["signed_off_at"]
    assert signed["payment"]["amount"] == "1500.00"
    assert notified == ["CLM-1001"]


def test_the_payment_records_who_signed_off_and_when(client):
    hold(client)
    signed = sign_off(client).json()
    assert signed["payment"] == {
        "amount": "1500.00",
        "signed_off_by": "Dana Whitfield",
        "signed_off_at": signed["sign_off"]["signed_off_at"],
    }


def test_the_payment_over_the_limit_is_refused_even_after_a_sign_off(client):
    hold(client)
    sign_off(client)
    refused = pay(client, "1500.00")
    assert refused.status_code == 403
    assert refused.json()["detail"] == (
        "A payment over $1,000.00 needs a handler's sign-off."
    )
    assert client.get("/api/claims/CLM-1001").json()["payment"]["amount"] == "1500.00"


def test_a_payment_over_the_limit_is_refused_whatever_the_claim(client):
    limit = "A payment over $1,000.00 needs a handler's sign-off."
    for claim_id in ["CLM-1001", "CLM-0000"]:
        refused = pay(client, "1500.00", claim_id)
        assert (refused.status_code, refused.json()["detail"]) == (403, limit)
    start(client)
    assert pay(client, "1500.00").status_code == 403
    assert pay(client, "1000.00").status_code == 409


def test_a_sign_off_pays_the_decided_payout_once(client):
    hold(client)
    first = sign_off(client).json()
    assert sign_off(client).json() == first
    paid = client.get("/api/claims/CLM-1001").json()
    assert paid["payment"]["amount"] == "1500.00"


def test_a_second_sign_off_changes_nothing(client, notified):
    hold(client)
    first = sign_off(client).json()
    assert sign_off(client).json() == first
    assert notified == ["CLM-1001"]


def test_a_sign_off_is_refused_for_an_unknown_claim(client, notified):
    hold(client)
    assert sign_off(client, claim_id="CLM-0000").status_code == 404
    assert status(client) == "awaiting_sign_off"
    assert notified == []


@pytest.mark.parametrize(
    ("name", "full_name"),
    [("marcus.oyelaran", "Marcus Oyelaran"), ("priya.raman", "Priya Raman")],
)
def test_a_handler_who_may_not_approve_cannot_sign_off(
    client, notified, name, full_name
):
    hold(client)
    refused = sign_off(client, name)
    assert refused.status_code == 403
    assert refused.json()["detail"] == (
        f"{full_name} can't sign off this payout: that takes a handler who can"
        " sign off payouts over the limit"
    )
    claim = client.get("/api/claims/CLM-1001").json()
    assert (claim["status"], claim["sign_off"]) == ("awaiting_sign_off", None)
    assert notified == []


def test_only_a_claim_waiting_for_sign_off_can_be_signed_off(client, notified):
    assert sign_off(client).status_code == 409
    start(client)
    assert sign_off(client).status_code == 409
    decide(client, APPROVE)
    assert sign_off(client).status_code == 409
    assert notified == []


def test_the_agent_is_told_only_after_the_sign_off_is_saved(client, monkeypatch):
    seen = []

    def check(claim_id):
        with db.engine().connect() as conn:
            seen.append(claims.claim_detail(conn, claim_id).sign_off is not None)

    monkeypatch.setattr(agent_service, "notify_signed_off", check)
    hold(client)
    sign_off(client)
    assert seen == [True]


def test_the_sign_off_stands_when_the_agent_cannot_be_reached(client, monkeypatch):
    def unreachable(*_args, **_kwargs):
        raise httpx.ConnectError("the agent is not running")

    monkeypatch.setattr(agent_service, "notify_signed_off", notify_signed_off)
    monkeypatch.setattr(httpx, "post", unreachable)
    hold(client)
    response = sign_off(client)
    assert response.status_code == 200
    assert response.json()["status"] == "decided"


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        (None, "http://127.0.0.1:8002"),
        ("", "http://127.0.0.1:8002"),
        ("http://127.0.0.1:8003", "http://127.0.0.1:8003"),
    ],
)
def test_the_agents_address_is_in_the_environment(monkeypatch, configured, expected):
    calls = []
    monkeypatch.setattr(httpx, "post", lambda url, **kwargs: calls.append(url))
    if configured is None:
        monkeypatch.delenv("UNDERCOVER_AGENT", raising=False)
    else:
        monkeypatch.setenv("UNDERCOVER_AGENT", configured)
    notify_signed_off("CLM-1001")
    assert calls == [f"{expected}/api/claims/CLM-1001/resume"]
