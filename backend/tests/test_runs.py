import re

import pytest

from backend.seed import seed
from backend.tests.stand_in_auth import signed_in
from backend.tests.test_workflow import APPROVE, decide, pay, start, status

SETTINGS = {"agents": 3, "model": "openai/gpt-6-luna", "effort": "low"}
DECLINE = {**APPROVE, "decision": "decline", "payout": "0.00"}


def fail(client, claim_id="CLM-1001", reason="The model timed out"):
    return client.post(f"/api/claims/{claim_id}/fail", json={"reason": reason})


def create(client, **changes):
    return client.post("/api/runs/dispatches", json={**SETTINGS, **changes})


def set_claims(client, run_id, *claim_ids):
    body = {"claim_ids": list(claim_ids)}
    return client.put(f"/api/runs/{run_id}/claims", json=body)


def finish(client, run_id):
    return client.post(f"/api/runs/{run_id}/finish")


def stop(client):
    return client.post("/api/runs/stop-running")


def current(client):
    return client.get("/api/dispatches/current").json()


def spend(client, run_id, claim_id, cost, milliseconds):
    call = {
        "run_id": run_id,
        "input_tokens": 1000,
        "output_tokens": 50,
        "cost": cost,
    }
    client.post(f"/api/claims/{claim_id}/model-calls", json=call)
    work = {"run_id": run_id, "milliseconds": milliseconds}
    client.post(f"/api/claims/{claim_id}/work-time", json=work)


def test_first_failure_sends_the_claim_back_with_an_error_step(client):
    start(client)
    assert fail(client).json()["status"] == "waiting"
    steps = client.get("/api/claims/CLM-1001/steps").json()
    assert steps == [{"kind": "error", "text": "Attempt 1 failed: The model timed out"}]


def test_second_failure_leaves_the_claim_for_a_handler(client):
    for _ in range(2):
        start(client)
        fail(client)
    assert status(client) == "needs_handler"
    assert start(client).status_code == 409
    assert fail(client).status_code == 409
    errors = client.get("/api/claims/CLM-1001/steps").json()
    assert [step["text"][:9] for step in errors] == ["Attempt 1", "Attempt 2"]


def test_only_a_claim_in_progress_can_fail(client):
    assert fail(client).status_code == 409
    assert fail(client, "CLM-0000").status_code == 404
    start(client)
    decide(client, APPROVE)
    assert fail(client).status_code == 409
    assert status(client) == "in_progress"


def test_a_claim_is_never_decided_or_paid_twice(client):
    start(client)
    decide(client, APPROVE)
    other = {**APPROVE, "payout": "300.00"}
    assert decide(client, other).status_code == 409
    assert client.get("/api/claims/CLM-1001").json()["decision"]["payout"] == "420.00"
    assert pay(client, "420.00").status_code == 200
    assert pay(client, "420.00").status_code == 200
    assert client.get("/api/claims/CLM-1001").json()["payment"]["amount"] == "420.00"
    assert pay(client, "300.00").status_code == 409


def test_reseeding_clears_the_attempts(client):
    start(client)
    fail(client)
    seed()
    start(client)
    assert fail(client).json()["status"] == "waiting"


def test_a_new_dispatch_is_running_with_its_settings(client):
    assert current(client) is None
    run = create(client).json()
    assert re.fullmatch(r"dispatch-[0-9a-f]{8}", run["run_id"])
    assert run == {
        **SETTINGS,
        "run_id": run["run_id"],
        "kind": "dispatch",
        "status": "running",
        "started_at": run["started_at"],
        "finished_at": None,
    }


@pytest.mark.parametrize("changes", [{"agents": 0}, {"agents": 26}, {"model": ""}])
def test_a_dispatch_needs_one_to_25_claim_agents_and_a_model(client, changes):
    assert create(client, **changes).status_code == 422


def test_every_setting_is_required(client):
    for field in SETTINGS:
        body = {name: value for name, value in SETTINGS.items() if name != field}
        response = client.post("/api/runs/dispatches", json=body)
        assert response.status_code == 422, field


def test_a_runs_claims_are_replaced_and_keep_their_order(client):
    run_id = create(client).json()["run_id"]
    set_claims(client, run_id, "CLM-1001")
    set_claims(client, run_id, "CLM-1003", "CLM-1002")
    claimed = [claim["claim_id"] for claim in current(client)["claims"]]
    assert claimed == ["CLM-1003", "CLM-1002"]
    set_claims(client, run_id)
    assert current(client)["claims"] == []


def test_an_unknown_run_is_404(client):
    assert set_claims(client, "dispatch-none", "CLM-1001").status_code == 404
    assert finish(client, "dispatch-none").status_code == 404


def test_the_latest_dispatch_is_current_with_where_its_claims_stand(client):
    create(client)
    run_id = create(client, agents=5).json()["run_id"]
    set_claims(client, run_id, "CLM-1001", "CLM-1002")
    started = start(client).json()
    assert started["status"] == "in_progress"
    decide(client, APPROVE)
    run = current(client)
    assert (run["run_id"], run["agents"], run["status"]) == (run_id, 5, "running")
    assert (run["run_milliseconds"], run["summary"]) == (None, None)
    first, second = run["claims"]
    assert first == {
        "claim_id": "CLM-1001",
        "status": "in_progress",
        "decision": "approve",
        "payout": "420.00",
        "started_at": first["started_at"],
        "cost": "0.000000",
        "milliseconds": 0,
    }
    assert first["started_at"]
    assert (second["status"], second["started_at"]) == ("waiting", None)


def test_a_dispatch_adds_up_only_what_was_spent_in_it(client):
    earlier = create(client).json()["run_id"]
    spend(client, earlier, "CLM-1001", "0.5", 900_000)
    run_id = create(client).json()["run_id"]
    set_claims(client, run_id, "CLM-1001", "CLM-1002")
    spend(client, run_id, "CLM-1001", "0.00043238", 1500)
    spend(client, run_id, "CLM-1001", "0.00010000", 500)
    spend(client, run_id, "CLM-1002", "0.00020000", 3000)
    spend(client, None, "CLM-1001", "0.25", 60_000)
    run = current(client)
    assert [(c["cost"], c["milliseconds"]) for c in run["claims"]] == [
        ("0.000532", 2000),
        ("0.000200", 3000),
    ]
    assert (run["cost"], run["milliseconds"]) == ("0.000732", 5000)


def test_finishing_builds_the_summary_from_the_records(client):
    ids = [f"CLM-{number}" for number in range(1001, 1008)]
    run_id = create(client).json()["run_id"]
    set_claims(client, run_id, *ids)
    for claim_id in ids[:6]:
        start(client, claim_id)
    decide(client, APPROVE, ids[0])
    pay(client, "420.00", ids[0])
    decide(client, {**APPROVE, "payout": "1500.00"}, ids[1])
    decide(client, DECLINE, ids[2])
    decide(client, {**DECLINE, "decision": "refer"}, ids[3])
    fail(client, ids[4])
    start(client, ids[4])
    fail(client, ids[4])
    finished = finish(client, run_id).json()
    assert finished["status"] == "finished"
    assert finished["finished_at"]
    run = current(client)
    assert run["summary"] == {
        "approved": 2,
        "declined": 1,
        "referred": 1,
        "awaiting_sign_off": [{"claim_id": ids[1], "payout": "1500.00"}],
        "needs_handler": [ids[4]],
        "in_progress": [ids[5]],
        "waiting": [ids[6]],
    }
    assert run["run_milliseconds"] >= 0
    # Signed off later, the claim moves on and the summary stays as it was.
    client.post(f"/api/claims/{ids[1]}/sign-off", headers=signed_in())
    later = current(client)
    assert later["summary"] == run["summary"]
    assert later["claims"][1]["status"] == "in_progress"


def test_stopping_marks_only_the_running_runs(client):
    done = create(client).json()["run_id"]
    finish(client, done)
    running = create(client).json()["run_id"]
    assert stop(client).json() == [running]
    assert stop(client).json() == []
    run = current(client)
    assert (run["status"], run["finished_at"]) == ("stopped", None)
    assert run["run_milliseconds"] is None


@pytest.mark.parametrize("stopped", [True, False])
def test_an_ended_run_stays_as_it_was(client, stopped):
    run_id = create(client).json()["run_id"]
    if stopped:
        stop(client)
    else:
        finish(client, run_id)
    assert finish(client, run_id).status_code == 409
    assert set_claims(client, run_id, "CLM-1001").status_code == 409


def test_a_reseed_empties_the_runs(client):
    create(client)
    seed()
    assert current(client) is None


def test_the_claim_instructions(client):
    claim = client.get("/api/instructions/claim")
    assert claim.headers["content-type"].startswith("text/plain")
    assert "UnderCover Agent" in claim.text
