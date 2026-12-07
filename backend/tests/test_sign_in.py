"""Who may do what: a handler's actions need a good sign-in."""

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.routing import APIRoute
from sqlalchemy import select

from backend import db, schema, sign_in
from backend.db import connection
from backend.main import app
from backend.routes.dependencies import signed_in
from backend.tests import stand_in_auth
from backend.tests.playing_the_service import change, improving, recorded
from backend.tests.stand_in_auth import bearer, token
from backend.tests.stand_in_auth import signed_in as headers_of
from backend.tests.test_sign_off import hold

# What the agent's service does, which carries the agent's key.
AGENT_OPERATIONS = {
    "start_claim",
    "add_step",
    "record_model_call",
    "record_work_time",
    "calculate_payout",
    "record_decision",
    "pay_claim",
    "fail_claim",
    "hold_for_sign_off",
    "create_dispatch",
    "set_run_claims",
    "finish_run",
    "stop_running_runs",
    "create_evaluation",
    "create_round",
    "set_round_stage",
    "propose_change",
    "propose_recipe",
    "record_proposal_decision",
    "record_improver_call",
    "plan_evaluations",
    "save_approved_version",
    "save_approved_recipe",
    "judge_round",
    "finish_round",
    "stop_failed_round",
    "stop_unfinished_rounds",
}
# A request each handler's action would accept from a senior handler.
HANDLER_REQUESTS = {
    "sign_off_claim": ("/api/claims/CLM-1001/sign-off", None),
    "start_dispatch": ("/api/dispatches", {"agents": 3}),
    "start_evaluation": (
        "/api/evaluations",
        {"set_name": "evaluation", "tiny": True, "agents": 3},
    ),
    "change_settings": ("/api/settings", None),
    "start_round": ("/api/rounds", None),
    "stop_round": ("/api/rounds/{round_id}/stop", None),
    "approve_proposal": ("/api/rounds/{round_id}/proposals/1/approve", None),
    "reject_proposal": (
        "/api/rounds/{round_id}/proposals/1/reject",
        {"reason": "No."},
    ),
}
BAD_SIGN_INS = {
    "no token": {},
    "not a token": bearer("not-a-token"),
    "expired": bearer(token(expires_in=-60)),
    "no expiry": bearer(token(expires_in=None)),
    "another key": bearer(token(key=ec.generate_private_key(ec.SECP256R1()))),
    "another audience": bearer(token(audience="anon")),
}


def writing_operations() -> dict[str, str]:
    """Each operation that is not a read, with its method."""
    return {
        operation["operationId"]: method
        for methods in app.openapi()["paths"].values()
        for method, operation in methods.items()
        if method != "get"
    }


def request_of(client, operation: str) -> tuple[str, object]:
    path, body = HANDLER_REQUESTS[operation]
    if operation == "change_settings":
        settings = client.get("/api/settings").json()["settings"]
        return path, {**settings, "agents": 1}
    if "{round_id}" in path:
        # A round with a proposal waiting, which a senior handler could act on.
        round_id = improving(client)
        recorded(client, round_id, "proposals/change", change())
        return path.format(round_id=round_id), body
    return path, body


def everything_stored() -> dict[str, list[tuple]]:
    with db.engine().connect() as conn:
        return {
            table.name: [tuple(row) for row in conn.execute(select(table))]
            for table in schema.metadata.sorted_tables
        }


def test_every_write_is_the_agents_or_a_handlers():
    assert set(writing_operations()) == AGENT_OPERATIONS | set(HANDLER_REQUESTS)


@pytest.fixture
def agent_asked(notified, started, evaluations_started, rounds_asked) -> list[list]:
    """Everything the backend asked of the agent's service."""
    return [notified, started, evaluations_started, rounds_asked]


@pytest.mark.parametrize("sign_in_headers", BAD_SIGN_INS.values(), ids=BAD_SIGN_INS)
@pytest.mark.parametrize("operation", HANDLER_REQUESTS)
def test_a_handlers_action_needs_a_good_sign_in(
    client, key_only, agent_asked, operation, sign_in_headers
):
    hold(client)
    path, body = request_of(client, operation)
    before = everything_stored()
    method = writing_operations()[operation]
    response = key_only.request(method, path, json=body, headers=sign_in_headers)
    assert response.status_code == 401
    assert everything_stored() == before
    assert agent_asked == [[], [], [], []]


@pytest.mark.parametrize("operation", HANDLER_REQUESTS)
def test_a_signed_in_stranger_is_refused(client, operation):
    hold(client)
    path, body = request_of(client, operation)
    before = everything_stored()
    method = writing_operations()[operation]
    stranger = headers_of("sam.stranger")
    response = client.request(method, path, json=body, headers=stranger)
    assert response.status_code == 403
    assert "isn't one of UnderCover's claims handlers" in response.json()["detail"]
    assert everything_stored() == before


def test_the_signed_in_handler_is_named(client, key_only):
    me = client.get("/api/me", headers=headers_of("marcus.oyelaran")).json()
    assert me == {
        "handler_id": "HND-02",
        "name": "Marcus Oyelaran",
        "role": "Claims Handler",
        "can_approve_over_limit": False,
    }
    assert key_only.get("/api/me").status_code == 401


def test_only_dana_whitfield_can_sign_off_over_the_limit(client):
    allowed = {
        name: client.get("/api/me", headers=headers_of(name)).json()[
            "can_approve_over_limit"
        ]
        for name in ("dana.whitfield", "marcus.oyelaran", "priya.raman")
    }
    assert allowed == {
        "dana.whitfield": True,
        "marcus.oyelaran": False,
        "priya.raman": False,
    }


def test_an_email_is_matched_however_it_is_capitalized(client):
    mine = bearer(token("Dana.Whitfield@UnderCover.example"))
    assert client.get("/api/me", headers=mine).json()["name"] == "Dana Whitfield"


def test_the_public_keys_are_found_under_the_projects_address(monkeypatch):
    monkeypatch.setenv("VITE_SUPABASE_URL", "https://project.supabase.co/")
    sign_in.keys.cache_clear()
    expected = "https://project.supabase.co/auth/v1/.well-known/jwks.json"
    assert sign_in.keys().uri == expected
    assert stand_in_auth.KEYS_PATH in expected


def test_a_sign_in_that_cannot_be_checked_says_so(client, monkeypatch):
    # Nothing listens on port 9, so the keys can't be fetched.
    monkeypatch.setenv("VITE_SUPABASE_URL", "http://127.0.0.1:9")
    sign_in.keys.cache_clear()
    response = client.get("/api/me", headers=headers_of())
    assert response.status_code == 503
    assert "Supabase Auth can't be reached" in response.json()["detail"]


def test_no_request_holds_two_connections():
    """A route that needs the handler and a connection asks for the handler first,
    which gives its own back before the route's is opened."""
    late = []
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        asked = [dependency.call for dependency in route.dependant.dependencies]
        both = signed_in in asked and connection in asked
        if both and asked.index(signed_in) > asked.index(connection):
            late.append(route.operation_id)
    assert late == []
