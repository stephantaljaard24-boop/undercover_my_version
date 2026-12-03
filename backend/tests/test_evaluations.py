"""Evaluations: copies of a set, never in the queue, scored against made-up answers."""

import json
import re

import httpx
import pytest
from sqlalchemy import func, select, update

from backend import agent_service, db, schema
from backend.agent_service import start_evaluation
from backend.tests.stand_in_auth import signed_in
from backend.tests.test_runs import create as create_dispatch
from backend.tests.test_runs import finish, spend, stop
from backend.tests.test_sign_off import sign_off
from backend.tests.test_workflow import APPROVE, decide, pay, start, status

SETTINGS = {
    "set_name": "evaluation",
    "tiny": True,
    "agents": 5,
    "version": 1,
    "round_id": None,
    "model": "openai/gpt-6-luna",
    "effort": "low",
}
DECLINE = {**APPROVE, "decision": "decline", "payout": "0.00"}


def create(client, **changes) -> dict:
    response = client.post("/api/runs/evaluations", json={**SETTINGS, **changes})
    assert response.status_code == 200, response.text
    return response.json()


def evaluation(client, run_id):
    return client.get(f"/api/evaluations/{run_id}").json()


def queue(client):
    return client.get("/api/claims").json()


def count(table) -> int:
    with db.engine().connect() as conn:
        return conn.execute(select(func.count()).select_from(table)).scalar_one()


def make_up_the_handlers(*answers: tuple[str, str]):
    """Replace the handlers' decisions on the tiny evaluation set with made-up ones."""
    table = schema.handler_decisions
    tiny = (table.c.set_name == "evaluation") & table.c.tiny
    with db.engine().begin() as conn:
        ids = conn.execute(
            select(table.c.claim_id).where(tiny).order_by(table.c.claim_id)
        ).scalars()
        for claim_id, (verdict, payout) in zip(ids.all(), answers, strict=True):
            row = tiny & (table.c.claim_id == claim_id)
            conn.execute(
                update(table).where(row).values(decision=verdict, payout=payout)
            )


def answer(client, claim_id, payout):
    """The agent's made-up approval or decline of a copy."""
    start(client, claim_id)
    body = {**APPROVE, "payout": payout} if payout else DECLINE
    decide(client, body, claim_id)


def test_a_seed_keeps_the_answer_key_out_of_the_queue(client):
    assert count(schema.held_out_claims) == 25
    assert count(schema.handler_decisions) == 50
    assert [c["claim_id"] for c in queue(client)] == [
        *(f"CLM-{n}" for n in range(1001, 1026)),
        "CLM-1901",
    ]
    for path in ("", "/steps", "/reads", "/evaluation"):
        assert client.get(f"/api/claims/CLM-1101{path}").status_code == 404


def test_the_security_claim_is_in_neither_evaluation_set(client):
    with db.engine().connect() as conn:
        kept = conn.execute(select(schema.handler_decisions.c.claim_id)).scalars().all()
        held = conn.execute(select(schema.held_out_claims.c.claim_id)).scalars().all()
    assert "CLM-1901" not in kept
    assert "CLM-1901" not in held
    sizes = {
        (name, tiny): len(create(client, set_name=name, tiny=tiny)["claim_ids"])
        for name in ("evaluation", "held_out")
        for tiny in (False, True)
    }
    assert sizes == {
        ("evaluation", False): 25,
        ("evaluation", True): 5,
        ("held_out", False): 25,
        ("held_out", True): 5,
    }


@pytest.mark.parametrize(
    ("set_name", "tiny", "size", "first"),
    [
        ("evaluation", False, 25, "CLM-10"),
        ("evaluation", True, 5, "CLM-10"),
        ("held_out", False, 25, "CLM-11"),
        ("held_out", True, 5, "CLM-11"),
    ],
)
def test_an_evaluation_copies_its_set_with_new_ids(client, set_name, tiny, size, first):
    before = queue(client)
    run = create(client, set_name=set_name, tiny=tiny)
    ids = run["claim_ids"]
    assert len(set(ids)) == size
    assert all(re.fullmatch(r"CLM-[0-9a-f]{8}", claim_id) for claim_id in ids)
    assert queue(client) == before
    detail = evaluation(client, run["run_id"])
    assert (detail["set_name"], detail["tiny"], detail["claim_count"]) == (
        set_name,
        tiny,
        size,
    )
    assert [claim["claim_id"] for claim in detail["claims"]] == ids
    originals = [claim["original_id"] for claim in detail["claims"]]
    assert originals == sorted(set(originals))
    assert all(original.startswith(first) for original in originals)
    copy = client.get(f"/api/claims/{ids[0]}").json()
    assert (copy["claim_id"], copy["status"]) == (ids[0], "waiting")
    assert originals[0] not in json.dumps(copy)


def test_a_copy_has_the_same_record_as_its_original(client):
    run = create(client, tiny=False)
    copy = client.get(f"/api/claims/{run['claim_ids'][0]}").json()
    original = client.get("/api/claims/CLM-1001").json()
    assert {**copy, "claim_id": "CLM-1001"} == original


@pytest.mark.parametrize(
    "changes", [{"set_name": "security"}, {"agents": 0}, {"agents": 26}]
)
def test_an_evaluation_needs_a_known_set_and_1_to_25_agents(client, changes):
    body = {**SETTINGS, **changes}
    assert client.post("/api/runs/evaluations", json=body).status_code == 422


def test_a_sign_off_on_a_copy_is_refused(client, notified):
    copy = create(client)["claim_ids"][0]
    answer(client, copy, "1500.00")
    assert status(client, copy) == "awaiting_sign_off"
    response = sign_off(client, claim_id=copy)
    assert response.status_code == 409
    assert "copy" in response.json()["detail"]
    assert status(client, copy) == "awaiting_sign_off"
    assert pay(client, "1500.00", copy).status_code == 403
    assert notified == []


def test_a_claim_says_which_evaluation_it_is_a_copy_for(client):
    run = create(client)
    copy = run["claim_ids"][0]
    found = client.get(f"/api/claims/{copy}/evaluation").json()
    assert found == {"run_id": run["run_id"]}
    assert client.get("/api/claims/CLM-1001/evaluation").json() is None
    assert client.get("/api/claims/CLM-0000/evaluation").status_code == 404


def test_the_measures_match_figures_worked_out_by_hand(client):
    make_up_the_handlers(
        ("approve", "100.00"),
        ("approve", "100.00"),
        ("approve", "200.00"),
        ("decline", "0.00"),
        ("approve", "50.00"),
    )
    run = create(client)
    run_id, ids = run["run_id"], run["claim_ids"]
    answer(client, ids[0], "101.00")  # Right, a dollar out: costs 1.00
    answer(client, ids[1], "101.01")  # Not right, over a dollar out: costs 1.01
    answer(client, ids[2], None)  # A wrongful decline: costs 1,500
    answer(client, ids[3], "1200.00")  # A wrongful approval, unpaid: costs 1,200
    # The fifth is not decided, which counts as a needless referral: costs 50
    spend(client, run_id, ids[0], "0.001", 1000)
    spend(client, run_id, ids[1], "0.002", 4000)
    finish(client, run_id)
    detail = evaluation(client, run_id)
    measures = detail["measures"]
    assert measures.pop("run_milliseconds") >= 0
    assert measures == {
        "decision_accuracy": "0.4000",
        "accuracy": "0.2000",
        "cost_of_mistakes": "2752.01",
        "straight_through": "0.8000",
        "cost_per_claim": "0.000600",
        "milliseconds_per_claim": 1000,
        # Four answers graded 2 by the judge's stand-in, and an F for the fifth.
        "grade": "1.60",
    }
    assert [claim["miss"] for claim in detail["claims"]] == [
        False,
        True,
        True,
        True,
        True,
    ]
    first = detail["claims"][0]
    assert (first["handler_decision"], first["handler_payout"]) == (
        "approve",
        "100.00",
    )
    assert (first["decision"], first["payout"]) == ("approve", "101.00")
    assert first["explanation"] == APPROVE["explanation"]
    assert (first["cost"], first["milliseconds"]) == ("0.001000", 1000)


def test_a_running_evaluation_shows_no_measures_and_judges_only_answers(client):
    make_up_the_handlers(*[("decline", "0.00")] * 5)
    run = create(client)
    answer(client, run["claim_ids"][0], None)
    detail = evaluation(client, run["run_id"])
    assert detail["measures"] is None
    assert [claim["miss"] for claim in detail["claims"]] == [False] + [None] * 4


def test_a_stopped_evaluation_counts_undecided_claims_as_referrals(client):
    make_up_the_handlers(*[("refer", "0.00")] * 4, ("decline", "0.00"))
    run = create(client)
    stop(client)
    detail = evaluation(client, run["run_id"])
    assert detail["status"] == "stopped"
    assert detail["measures"] == {
        "decision_accuracy": "0.8000",
        "accuracy": "0.8000",
        "cost_of_mistakes": "50.00",
        "straight_through": "0.0000",
        "cost_per_claim": "0.000000",
        "milliseconds_per_claim": 0,
        "run_milliseconds": None,
        "grade": None,
    }


def test_the_evaluations_are_listed_newest_first_without_dispatches(client):
    assert client.get("/api/evaluations").json() == []
    first = create(client)["run_id"]
    dispatch = create_dispatch(client).json()["run_id"]
    second = create(client, set_name="held_out", agents=25)["run_id"]
    listed = client.get("/api/evaluations").json()
    assert [run["run_id"] for run in listed] == [second, first]
    newest = listed[0]
    assert (newest["set_name"], newest["agents"], newest["claim_count"]) == (
        "held_out",
        25,
        5,
    )
    assert (newest["model"], newest["effort"]) == ("openai/gpt-6-luna", "low")
    assert "claims" not in newest
    assert client.get(f"/api/evaluations/{dispatch}").status_code == 404
    assert client.get("/api/evaluations/evaluation-none").status_code == 404


def test_starting_an_evaluation_asks_the_agent_and_writes_nothing(
    client, evaluations_started
):
    body = {"set_name": "held_out", "tiny": True, "agents": 5}
    response = client.post("/api/evaluations", json=body, headers=signed_in())
    assert (response.status_code, response.json()) == (202, body)
    assert evaluations_started == [("held_out", True, 5)]
    assert count(schema.runs) == 0


def test_the_agent_is_asked_with_the_set_and_n(client, monkeypatch):
    asked = []

    def post(url, json=None, **_kwargs):
        asked.append((url, json))
        return httpx.Response(202, request=httpx.Request("POST", url))

    monkeypatch.setattr(agent_service, "start_evaluation", start_evaluation)
    monkeypatch.setattr(httpx, "post", post)
    body = {"set_name": "evaluation", "tiny": False, "agents": 25}
    assert (
        client.post("/api/evaluations", json=body, headers=signed_in()).status_code
        == 202
    )
    assert asked == [("http://127.0.0.1:8002/api/evaluations", body)]
