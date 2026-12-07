"""Who may call what: every operation is open, for the agent's key, for either the
key or a signed-in handler, or for a signed-in handler alone."""

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import agent_key
from backend.main import app
from backend.tests.agents_key import AGENT_KEY, AGENTS_HEADERS
from backend.tests.stand_in_auth import signed_in

OPEN = {"health"}
KEY_ONLY = {
    "start_claim",
    "add_step",
    "record_model_call",
    "record_work_time",
    "calculate_payout",
    "record_decision",
    "pay_claim",
    "fail_claim",
    "hold_for_sign_off",
    "get_current_configuration",
    "get_run_configuration",
    "get_improver_instructions",
    "get_improver_results",
    "create_dispatch",
    "set_run_claims",
    "finish_run",
    "stop_running_runs",
    "create_evaluation",
    "plan_evaluations",
    "save_approved_version",
    "save_approved_recipe",
    "judge_round",
    "create_round",
    "get_round_state",
    "set_round_stage",
    "propose_change",
    "propose_recipe",
    "record_proposal_decision",
    "record_improver_call",
    "finish_round",
    "stop_failed_round",
    "stop_unfinished_rounds",
}
KEY_OR_HANDLER = {
    "list_claims",
    "get_claim",
    "get_policy",
    "get_customer",
    "get_agent_api",
}
HANDLER_ONLY = {
    "get_me",
    "list_steps",
    "sign_off_claim",
    "start_dispatch",
    "get_current_dispatch",
    "start_evaluation",
    "list_evaluations",
    "get_evaluation",
    "get_claim_evaluation",
    "get_settings",
    "change_settings",
    "list_versions",
    "get_version_diff",
    "list_recipes",
    "get_recipe_diff",
    "list_rounds",
    "get_round",
    "start_round",
    "stop_round",
    "approve_proposal",
    "reject_proposal",
}
CLASSIFIED = OPEN | KEY_ONLY | KEY_OR_HANDLER | HANDLER_ONLY
WRONG_KEY = {agent_key.HEADER: "not-" + AGENT_KEY}


def operations(api: FastAPI) -> dict[str, tuple[str, str]]:
    """Each operation's id with its method and path, its parameters filled in."""
    found = {}
    for path, methods in api.openapi()["paths"].items():
        for method, operation in methods.items():
            found[operation["operationId"]] = (method, re.sub(r"{\w+}", "1", path))
    return found


def unclassified(api: FastAPI) -> set[str]:
    return set(operations(api)) - CLASSIFIED


def refused(client: TestClient, operation: str, headers: dict[str, str]) -> bool:
    method, path = operations(app)[operation]
    return client.request(method, path, headers=headers).status_code == 401


def test_every_operation_is_classified():
    assert unclassified(app) == set()
    assert set(operations(app)) >= CLASSIFIED


def test_an_operation_that_is_not_in_the_table_is_found():
    other = FastAPI()
    other.get("/api/new", operation_id="a_new_operation")(lambda: None)
    assert unclassified(other) == {"a_new_operation"}


def test_the_table_holds_each_operation_once():
    sets = [OPEN, KEY_ONLY, KEY_OR_HANDLER, HANDLER_ONLY]
    assert sum(len(s) for s in sets) == len(CLASSIFIED)


def test_who_may_call_what(anonymous):
    handler = signed_in()
    wrong = []
    for operation in sorted(CLASSIFIED):
        no_key_needed = operation in OPEN
        attempts = {
            "no credentials": ({}, no_key_needed),
            "the key": (AGENTS_HEADERS, operation not in HANDLER_ONLY),
            "a wrong key": (WRONG_KEY, no_key_needed),
            "a handler": (handler, operation not in KEY_ONLY),
            "a handler and a wrong key": (
                {**handler, **WRONG_KEY},
                operation not in KEY_ONLY,
            ),
            "a handler and the key": ({**handler, **AGENTS_HEADERS}, True),
        }
        for who, (headers, passes) in attempts.items():
            if refused(anonymous, operation, headers) == passes:
                wrong.append(f"{operation} with {who}")
    assert wrong == []


def test_an_agent_route_answers_by_the_key(anonymous):
    path = "/api/claims/CLM-1001/steps"
    step = {
        "kind": "reply",
        "text": "Looking at it.",
        "source": None,
        "refused_by": None,
    }
    refusal = anonymous.post(path, json=step)
    assert (refusal.status_code, refusal.json()) == (
        401,
        {"detail": "The agent's key is missing or wrong."},
    )
    assert anonymous.post(path, json=step, headers=WRONG_KEY).status_code == 401
    assert anonymous.post(path, json=step, headers=AGENTS_HEADERS).status_code == 200


def test_a_shared_read_takes_the_key_or_a_handler(anonymous):
    path = "/api/claims/CLM-1001"
    assert anonymous.get(path, headers=AGENTS_HEADERS).status_code == 200
    assert anonymous.get(path, headers=signed_in()).status_code == 200
    refusal = anonymous.get(path)
    assert (refusal.status_code, refusal.json()) == (
        401,
        {"detail": "Sign in to do this."},
    )


def test_the_key_does_not_stand_in_for_a_handler(anonymous):
    refused_actions = [
        anonymous.post("/api/claims/CLM-1001/sign-off", headers=AGENTS_HEADERS),
        anonymous.post("/api/dispatches", json={"agents": 3}, headers=AGENTS_HEADERS),
        anonymous.post("/api/rounds", headers=AGENTS_HEADERS),
    ]
    assert [r.status_code for r in refused_actions] == [401, 401, 401]


def test_with_no_key_set_a_handler_is_served_and_no_key_gets_through(
    anonymous, monkeypatch
):
    monkeypatch.delenv(agent_key.VARIABLE)
    assert anonymous.get("/api/claims", headers=signed_in()).status_code == 200
    assert anonymous.get("/api/me", headers=signed_in()).status_code == 200
    assert refused(anonymous, "start_claim", AGENTS_HEADERS)
    assert refused(anonymous, "list_claims", AGENTS_HEADERS)
    assert refused(anonymous, "start_claim", {agent_key.HEADER: ""})
    monkeypatch.setenv(agent_key.VARIABLE, "")
    assert refused(anonymous, "start_claim", {agent_key.HEADER: ""})
    assert anonymous.get("/api/health").status_code == 200


def test_the_api_has_no_input_for_the_key():
    assert agent_key.HEADER.lower() not in str(app.openapi()).lower()
