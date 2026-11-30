"""The settings: their starting values, who may change them and what they change."""

import pytest

from backend.tests.stand_in_auth import signed_in
from backend.tests.test_sign_off import sign_off
from backend.tests.test_workflow import APPROVE, decide, pay, start, status

STARTING = {
    "approval_limit": "1000.00",
    "floors": {"accuracy": "0.6", "grade": "1"},
    "noise": {
        "accuracy": "0.1",
        "grade": "0.15",
        "cost_per_claim": "0.15",
        "seconds_per_claim": "0.15",
    },
    "tolerance": {
        "accuracy": "0.1",
        "grade": "0.15",
        "cost_per_claim": "1",
        "seconds_per_claim": "0.25",
    },
    "round_limit": "0.50",
    "agents": 25,
}


def read(client) -> dict:
    return client.get("/api/settings").json()


def change(client, name="dana.whitfield", **changes):
    body = {**read(client)["settings"], **changes}
    return client.put("/api/settings", json=body, headers=signed_in(name))


def test_the_settings_start_with_the_labs_values_and_name_nobody(client):
    view = read(client)
    assert view["settings"] == STARTING
    assert [entry["changed_by"] for entry in view["history"]] == [None]


def test_a_change_records_who_made_it_and_when(client):
    changed = change(client, agents=10, round_limit="0.75")
    assert changed.status_code == 200, changed.text
    view = changed.json()
    assert (view["settings"]["agents"], view["settings"]["round_limit"]) == (10, "0.75")
    newest, first = view["history"]
    assert newest["changed_by"] == "Dana Whitfield"
    assert newest["changed_at"] > first["changed_at"]
    assert first["settings"] == STARTING
    assert read(client) == view


@pytest.mark.parametrize("name", ["marcus.oyelaran", "priya.raman"])
def test_a_handler_who_may_not_change_the_settings_changes_nothing(client, name):
    before = read(client)
    refused = change(client, name, agents=1)
    assert refused.status_code == 403
    assert "can't change the settings" in refused.json()["detail"]
    assert read(client) == before


@pytest.mark.parametrize(
    "changes",
    [
        {"approval_limit": "-1.00"},
        {"approval_limit": "10.005"},
        {"round_limit": "0.00"},
        {"round_limit": "101.00"},
        {"agents": 0},
        {"agents": 26},
        {"floors": {"accuracy": "1.1", "grade": "1"}},
        {"floors": {"accuracy": "0.6", "grade": "3.5"}},
        {"noise": {**STARTING["noise"], "cost_per_claim": "-0.1"}},
        {"tolerance": {**STARTING["tolerance"], "seconds_per_claim": "11"}},
    ],
)
def test_a_value_outside_its_range_is_refused(client, changes):
    before = read(client)
    assert change(client, **changes).status_code == 422
    assert read(client) == before


def test_a_new_limit_applies_to_the_next_decision(client):
    assert change(client, approval_limit="500.00").status_code == 200
    start(client)
    decided = decide(client, {**APPROVE, "payout": "800.00"}).json()
    assert decided["status"] == "awaiting_sign_off"
    assert decided["decision"]["approval_limit"] == "500.00"
    blocked = pay(client, "800.00")
    assert blocked.json()["detail"] == (
        "A payout over $500.00 needs a handler's sign-off."
    )


def test_a_later_change_neither_holds_nor_frees_an_earlier_decision(client):
    start(client)
    decide(client, {**APPROVE, "payout": "800.00"})
    start(client, "CLM-1002")
    decide(client, {**APPROVE, "payout": "1500.00"}, "CLM-1002")
    change(client, approval_limit="500.00")
    assert pay(client, "800.00").json()["status"] == "decided"
    change(client, approval_limit="5000.00")
    assert pay(client, "1500.00", "CLM-1002").status_code == 403
    assert status(client, "CLM-1002") == "awaiting_sign_off"
    assert sign_off(client, claim_id="CLM-1002").status_code == 200


def test_the_models_allowed_are_the_files_with_their_efforts_and_prices(
    client, monkeypatch
):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    models = read(client)["models"]
    assert [m["model"] for m in models] == [
        "openai/gpt-6-luna",
        "google/gemini-3.5-flash-lite",
        "deepseek/deepseek-v4.1-flash",
    ]
    assert models[0] == {
        "model": "openai/gpt-6-luna",
        "efforts": ["none", "low", "medium"],
        "input_price": "0.1",
        "output_price": "0.5",
    }


def test_with_model_name_it_is_the_only_model_at_no_price(client, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert read(client)["models"] == [
        {
            "model": "openrouter/free",
            "efforts": ["default"],
            "input_price": "0",
            "output_price": "0",
        }
    ]
