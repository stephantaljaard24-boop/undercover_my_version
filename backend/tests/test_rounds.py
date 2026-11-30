"""Rounds of improvement in the backend: what they record, spend, keep and refuse."""

import pytest
from fastapi import HTTPException

from backend import agent_service
from backend.tests import playing_the_service as service
from backend.tests.playing_the_service import (
    approved_change,
    change,
    create_round,
    decide,
    improving,
    new_evaluation,
    record,
    recorded,
    run_planned,
    shown,
    work,
)
from backend.tests.stand_in_auth import signed_in
from backend.tests.stand_in_judge import answer
from backend.tests.test_runs import create as create_dispatch
from backend.tests.test_settings import change as change_settings


def standings(client) -> dict[int, str]:
    return {v["version"]: v["standing"] for v in client.get("/api/versions").json()}


def current_version(client) -> int:
    return client.get("/api/configurations/current").json()["version"]


def test_a_round_copies_the_recipe_the_version_and_the_settings(client):
    state = create_round(client)
    assert state["stage"] == "first_evaluations"
    assert state["recipe"].startswith("1. Call read_results")
    assert (state["base_version"], state["agents"]) == (1, 25)
    assert state["may_propose"] == ["change", "recipe"]
    change_settings(client, agents=3, round_limit="2.00")
    view = shown(client, state["round_id"])
    assert (view["settings"]["agents"], view["settings"]["round_limit"]) == (
        25,
        "0.50",
    )
    after = client.get(f"/api/runs/rounds/{state['round_id']}").json()
    assert (after["agents"], after["limit"]) == (25, "0.50")


def test_only_one_round_is_open_at_a_time(client):
    round_id = create_round(client)["round_id"]
    refused = client.post("/api/runs/rounds", json={"handler": "Dana Whitfield"})
    assert refused.status_code == 409
    assert round_id in refused.json()["detail"]


def test_the_first_evaluations_are_the_ones_the_version_lacks(client):
    round_id = create_round(client)["round_id"]
    plan = run_planned(client, round_id, "first")
    assert plan["sets"] == ["evaluation", "held_out", "held_out"]
    assert shown(client, round_id)["progress"] == 3
    recorded(client, round_id, "finish", {"reason": "Done."})
    second = create_round(client)["round_id"]
    assert recorded(client, second, "plan", {"purpose": "first"})["sets"] == []


def test_a_versions_scores_count_only_what_rounds_ran_on_whole_sets(client):
    round_id = improving(client, right=20)
    scored = client.get("/api/versions").json()[0]["held_out"]
    assert scored == {
        "runs": 2,
        "accuracy": "0.8000",
        # Every answer is graded 2 by the judge's stand-in.
        "grade": "2.00",
        "cost_per_claim": "0.001000",
        "seconds_per_claim": "1.0",
    }
    outside = {
        "agents": 5,
        "version": 1,
        "model": "openai/gpt-6-luna",
        "effort": "low",
        "set_name": "held_out",
        "round_id": None,
    }
    for tiny in (False, True):
        made = client.post("/api/runs/evaluations", json={**outside, "tiny": tiny})
        work(client, made.json(), right=0, cost="0.009")
    assert client.get("/api/versions").json()[0]["held_out"] == scored
    assert shown(client, round_id)["evaluations"][0]["version"] == 1


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"set_name": "held_out", "tiny": True}, "whole sets"),
        ({"version": 7}, "7"),
    ],
)
def test_a_round_evaluates_whole_sets_on_the_version_under_test(
    client, changes, reason
):
    round_id = create_round(client)["round_id"]
    body = {
        "agents": 5,
        "version": 1,
        "model": "openai/gpt-6-luna",
        "effort": "low",
        "set_name": "held_out",
        "tiny": False,
        "round_id": round_id,
        **changes,
    }
    refused = client.post("/api/runs/evaluations", json=body)
    assert refused.status_code in (404, 409)
    assert reason in refused.json()["detail"]


def test_a_proposal_changes_nothing_until_it_is_approved(client):
    round_id = improving(client)
    before = client.get("/api/versions").json()
    number = recorded(client, round_id, "proposals/change", change())["number"]
    view = shown(client, round_id)
    assert view["stage"] == "change_waiting"
    (proposal,) = view["proposals"]
    assert (proposal["model_before"], proposal["effort"]) == (
        "openai/gpt-6-luna",
        "medium",
    )
    assert {"change": "added", "text": change()["instructions"]} in proposal["lines"]
    assert client.get("/api/versions").json() == before
    assert record(client, round_id, "version").status_code == 409
    assert decide(client, round_id, number, True).json()["stage"] == "evaluating"
    assert client.get("/api/versions").json() == before
    saved = recorded(client, round_id, "version")
    assert (saved["version"], saved["approved_by"], saved["based_on"]) == (
        2,
        "Dana Whitfield",
        1,
    )
    assert saved["proposed_by"] == "The improver"
    assert standings(client) == {1: "current", 2: "under_test"}


def test_a_rejection_keeps_its_reason_and_another_may_be_proposed(client):
    round_id = improving(client)
    number = recorded(client, round_id, "proposals/change", change())["number"]
    assert decide(client, round_id, number, False).status_code == 422
    state = decide(client, round_id, number, False, "Too vague.").json()
    assert (state["stage"], state["may_propose"]) == (
        "improving",
        ["change", "recipe"],
    )
    assert record(client, round_id, "version").status_code == 409
    second = recorded(client, round_id, "proposals/change", change())
    assert second == {"number": 2}
    first = shown(client, round_id)["proposals"][0]
    assert (first["approved"], first["rejection"]) == (False, "Too vague.")


def test_only_the_waiting_proposal_can_be_decided(client):
    round_id = improving(client)
    assert decide(client, round_id, 1, True).status_code == 404
    number = recorded(client, round_id, "proposals/change", change())["number"]
    assert decide(client, round_id, number, True).status_code == 200
    again = decide(client, round_id, number, True)
    assert again.status_code == 409


@pytest.mark.parametrize("changes", [{"model": "openai/gpt-9"}, {"effort": "high"}])
def test_a_model_outside_those_allowed_is_never_recorded(client, changes):
    round_id = improving(client)
    refused = record(client, round_id, "proposals/change", change(**changes))
    assert refused.status_code == 409
    assert "isn't allowed" in refused.json()["detail"]
    assert shown(client, round_id)["proposals"] == []


def test_a_better_version_is_kept_and_becomes_current(client):
    round_id = approved_change(client, right=15)
    run_planned(client, round_id, "version", right=22)
    assert shown(client, round_id)["progress"] == 3
    verdict = recorded(client, round_id, "verdict")
    assert (verdict["kept"], verdict["why"]) == (True, "Accuracy improved.")
    assert verdict["held_out_before"]["accuracy"] == "0.6000"
    assert verdict["held_out_after"]["accuracy"] == "0.8800"
    assert verdict["evaluation_after"]["runs"] == 1
    assert current_version(client) == 2
    assert standings(client) == {1: "kept", 2: "current"}
    state = client.get(f"/api/runs/rounds/{round_id}").json()
    assert (state["stage"], state["may_propose"]) == ("verdict", ["recipe"])


def test_a_worse_version_is_rolled_back(client):
    round_id = approved_change(client, right=20)
    run_planned(client, round_id, "version", right=10)
    verdict = recorded(client, round_id, "verdict")
    assert verdict["kept"] is False
    assert current_version(client) == 1
    assert standings(client)[2] == "rolled_back"


def test_a_version_the_judge_cannot_grade_is_rolled_back(client, judge_stand_in):
    round_id = approved_change(client, right=15)
    judge_stand_in.reply = lambda _: (500, {"error": {"code": 500, "message": "x"}})
    run_planned(client, round_id, "version", right=22)
    verdict = recorded(client, round_id, "verdict")
    assert (verdict["kept"], verdict["why"]) == (False, "It has no grade.")
    judge_stand_in.reply = lambda _: (200, answer())


def test_a_version_whose_evaluations_did_not_finish_is_rolled_back(client):
    round_id = approved_change(client)
    verdict = recorded(client, round_id, "verdict")
    assert verdict["why"] == "Its three evaluations didn't all finish."
    assert standings(client)[2] == "rolled_back"


def test_an_evaluation_likely_to_pass_the_limit_is_refused(client):
    # The first evaluations cost 75 claims x $0.005 = $0.375 of the $0.50, so the
    # new version's 75 claims at $0.005 can't be afforded.
    round_id = improving_at(client, "0.005")
    number = recorded(client, round_id, "proposals/change", change())["number"]
    decide(client, round_id, number, True)
    recorded(client, round_id, "version")
    refused = record(client, round_id, "plan", {"purpose": "version"})
    assert refused.status_code == 409
    assert refused.json()["detail"] == (
        "The evaluations could cost about $0.38, and $0.12 of the round's limit is "
        "left."
    )
    view = shown(client, round_id)
    assert (view["stage"], view["kept"]) == ("verdict", False)
    assert view["why"].startswith("The round couldn't afford its evaluations.")
    assert standings(client)[2] == "rolled_back"
    assert len(view["evaluations"]) == 3


def improving_at(client, cost: str) -> str:
    round_id = create_round(client)["round_id"]
    run_planned(client, round_id, "first", 15, cost=cost)
    recorded(client, round_id, "stage", {"stage": "improving"})
    return round_id


def test_a_spent_round_starts_no_more_claims_and_stops_the_evaluation(client):
    round_id = create_round(client)["round_id"]
    run = new_evaluation(client, round_id, 1, "held_out")
    first, second = run["claim_ids"][:2]
    assert client.post(f"/api/claims/{first}/start").is_success
    record(
        client,
        round_id,
        "model-calls",
        {"input_tokens": 1, "output_tokens": 1, "cost": "0.50"},
    )
    refused = client.post(f"/api/claims/{second}/start")
    assert refused.status_code == 409
    assert "has spent its limit" in refused.json()["detail"]
    finished = client.post(f"/api/runs/{run['run_id']}/finish").json()
    assert finished["status"] == "stopped"
    view = shown(client, round_id)
    assert view["evaluations"][0]["status"] == "stopped"
    assert view["cost"] == "0.500000"


def test_a_rounds_cost_is_its_calls_its_claims_and_its_grades(client):
    round_id = create_round(client)["round_id"]
    work(client, new_evaluation(client, round_id, 1, "held_out"), 25, cost="0.001")
    use = {"input_tokens": 100, "output_tokens": 10, "cost": "0.004"}
    recorded(client, round_id, "model-calls", use)
    # 25 claims at $0.001, 25 grades at $0.00002 and one call at $0.004.
    assert shown(client, round_id)["cost"] == "0.029500"


def stop_as(client, round_id, name="dana.whitfield"):
    path = f"/api/rounds/{round_id}/stop"
    return client.post(path, headers=signed_in(name))


def test_a_stopped_round_records_nothing_more_but_what_calls_used(client, rounds_asked):
    round_id = approved_change(client)
    run = new_evaluation(client, round_id, 2, "evaluation")
    stopped = stop_as(client, round_id)
    assert stopped.status_code == 200, stopped.text
    view = stopped.json()
    assert (view["stage"], view["ending"]) == (
        "stopped",
        "Stopped by Dana Whitfield.",
    )
    assert view["kept"] is False
    assert view["evaluations"][-1]["status"] == "stopped"
    assert rounds_asked == [(round_id,)]
    assert current_version(client) == 1
    for path, body in [
        ("stage", {"stage": "improving"}),
        ("proposals/change", change()),
        ("proposals/recipe", {"recipe": "x", "reason": "y"}),
        ("plan", {"purpose": "version"}),
        ("version", None),
        ("recipe", None),
        ("verdict", None),
        ("finish", {"reason": "Done."}),
    ]:
        assert record(client, round_id, path, body).status_code == 409, path
    assert client.post(f"/api/claims/{run['claim_ids'][0]}/start").status_code == 409
    assert client.post(f"/api/runs/{run['run_id']}/finish").status_code == 409
    use = {"input_tokens": 1, "output_tokens": 1, "cost": "0.001"}
    assert record(client, round_id, "model-calls", use).status_code == 200
    assert stop_as(client, round_id).status_code == 409


def test_a_stop_after_the_verdict_keeps_the_version(client):
    round_id = approved_change(client, right=15)
    run_planned(client, round_id, "version", right=22)
    recorded(client, round_id, "verdict")
    stop_as(client, round_id)
    assert current_version(client) == 2


def test_a_finish_rolls_back_a_version_never_evaluated(client):
    round_id = approved_change(client)
    finished = recorded(client, round_id, "finish", {"reason": "It gave up."})
    assert finished["stage"] == "finished"
    view = shown(client, round_id)
    assert (view["kept"], view["ending"]) == (False, "It gave up.")
    assert standings(client)[2] == "rolled_back"


def test_a_restart_stops_rounds_mid_work_and_spares_those_waiting(client):
    waiting = improving(client)
    recorded(client, waiting, "proposals/change", change())
    assert client.post("/api/runs/rounds/stop-unfinished").json() == []
    assert shown(client, waiting)["stage"] == "change_waiting"
    decide(client, waiting, 1, True)
    assert client.post("/api/runs/rounds/stop-unfinished").json() == [waiting]
    view = shown(client, waiting)
    assert (view["stage"], view["ending"]) == (
        "stopped",
        "The agent's service was restarted.",
    )


def test_a_new_recipe_is_saved_once_approved_and_a_round_saves_one(client):
    round_id = approved_change(client, right=15)
    early = record(client, round_id, "proposals/recipe", {"recipe": "x", "reason": "y"})
    assert early.status_code == 409
    run_planned(client, round_id, "version", right=22)
    recorded(client, round_id, "verdict")
    new = {"recipe": "1. Read the results.", "reason": "Shorter."}
    number = recorded(client, round_id, "proposals/recipe", new)["number"]
    assert shown(client, round_id)["stage"] == "recipe_waiting"
    assert len(client.get("/api/recipes").json()) == 1
    assert decide(client, round_id, number, True).json()["stage"] == "verdict"
    saved = recorded(client, round_id, "recipe")
    assert (saved["version"], saved["text"]) == (2, new["recipe"])
    assert record(client, round_id, "recipe").status_code == 409
    again = record(client, round_id, "proposals/recipe", new)
    assert again.json()["detail"] == "This round has already saved a new recipe."
    recorded(client, round_id, "finish", {"reason": "Done."})
    assert create_round(client)["recipe"] == new["recipe"]
    assert client.get("/api/rounds").json()[1]["recipe_version"] == 1


def test_the_rounds_are_listed_newest_first(client):
    first = create_round(client)["round_id"]
    recorded(client, first, "finish", {"reason": "Done."})
    second = create_round(client)["round_id"]
    assert [r["round_id"] for r in client.get("/api/rounds").json()] == [
        second,
        first,
    ]
    assert client.get("/api/rounds/round-none").status_code == 404


def test_a_start_and_a_decision_are_passed_to_the_service(client, rounds_asked):
    dana = signed_in()
    started = client.post("/api/rounds", headers=dana)
    assert (started.status_code, started.json()) == (
        202,
        {"round_id": "round-1a2b3c4d"},
    )
    path = "/api/rounds/round-1a2b3c4d/proposals/2"
    assert client.post(f"{path}/approve", headers=dana).status_code == 202
    rejected = client.post(f"{path}/reject", json={"reason": "No."}, headers=dana)
    assert rejected.status_code == 202
    assert rounds_asked == [
        ("start", "Dana Whitfield"),
        ("round-1a2b3c4d", 2, "Dana Whitfield"),
        ("round-1a2b3c4d", 2, "Dana Whitfield", "No."),
    ]
    # The backend records nothing of its own.
    assert client.get("/api/rounds").json() == []


def test_the_services_refusal_is_passed_back(client, monkeypatch):
    def busy(*_args):
        raise HTTPException(409, "A dispatch is already running.")

    monkeypatch.setattr(agent_service, "approve", busy)
    path = "/api/rounds/round-1/proposals/1/approve"
    refused = client.post(path, headers=signed_in())
    assert refused.json() == {"detail": "A dispatch is already running."}


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/api/rounds", None),
        ("/api/rounds/{round_id}/stop", None),
        ("/api/rounds/{round_id}/proposals/1/approve", None),
        ("/api/rounds/{round_id}/proposals/1/reject", {"reason": "No."}),
    ],
)
def test_marcus_oyelaran_may_not_run_the_improver(client, rounds_asked, path, body):
    round_id = service.improving(client)
    recorded(client, round_id, "proposals/change", change())
    before = shown(client, round_id)
    refused = client.post(
        path.format(round_id=round_id),
        json=body,
        headers=signed_in("marcus.oyelaran"),
    )
    assert refused.status_code == 403
    assert refused.json()["detail"].startswith("Marcus Oyelaran can't")
    assert shown(client, round_id) == before
    assert rounds_asked == []


def test_a_dispatch_can_run_while_a_round_waits(client):
    round_id = improving(client)
    recorded(client, round_id, "proposals/change", change())
    assert create_dispatch(client).status_code == 200
