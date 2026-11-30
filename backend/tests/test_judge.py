"""The judge: how an evaluation's explanations are graded as it finishes."""

import time
from decimal import Decimal

import pytest
from sqlalchemy import event

from backend import db, judge
from backend.data import load_json
from backend.tests.stand_in_judge import PATH, answer
from backend.tests.test_evaluations import SETTINGS, create, evaluation
from backend.tests.test_evaluations import answer as agent_answer
from backend.tests.test_runs import finish, spend, stop

HANDLERS = load_json("evals/decisions.json")


def decided(client, *rationales: str | None, tiny: bool = True) -> dict:
    """An evaluation whose copies the agent decided with these explanations; a
    copy given None is left undecided."""
    run = create(client, tiny=tiny)
    for claim_id, rationale in zip(run["claim_ids"], rationales, strict=True):
        if rationale is None:
            continue
        client.post(f"/api/claims/{claim_id}/start")
        body = {
            "decision": "decline",
            "payout": "0.00",
            "explanation": rationale,
            "policy_section": "3. Trip Delay",
        }
        assert client.post(f"/api/claims/{claim_id}/decision", json=body).is_success
    return run


def grading_by_rationale(replies: dict[str, tuple[int, dict]]):
    return lambda request: replies[request["state"]["agent"]["rationale"]]


def graded(client, run) -> dict:
    assert finish(client, run["run_id"]).status_code == 200
    return evaluation(client, run["run_id"])


def test_the_letter_is_the_most_likely_grade_not_the_score_rounded():
    answers = judge.Answers.model_validate(
        {
            "grade": {
                "score": 1.6,
                "probabilities": {"0": 0.1, "1": 0.5, "2": 0.1, "3": 0.3},
            },
            "same_grounds": {"noul": 0.5},
            "same_section": {"noul": 0.49},
        }
    )
    judged = judge.judgement_of(answers, Decimal(0))
    assert (judged.letter, judged.grade) == ("C", Decimal("1.6"))


def test_each_claim_is_graded_and_the_checks_are_yes_from_a_half(
    client, judge_stand_in
):
    judge_stand_in.reply = lambda _: (
        200,
        answer(1.6, (0.1, 0.5, 0.1, 0.3), same_grounds=0.5, same_section=0.49),
    )
    found = graded(client, decided(client, *["Too late."] * 5))
    assert found["claims"][0]["grade"] == {
        "letter": "C",
        "grade": "1.60",
        "same_grounds": True,
        "same_section": False,
    }
    assert found["measures"]["grade"] == "1.60"
    assert found["judge_cost"] == "0.000100"


def test_the_judge_is_sent_the_labs_questions_and_both_answers(client, judge_stand_in):
    graded(client, decided(client, "Too late.", None, None, None, None))
    (asked,) = judge_stand_in.asked
    assert asked["path"] == PATH
    assert asked["model"] == "typesafe/jev-1.13"
    assert set(asked["questions"]) == {"grade", "same_grounds", "same_section"}
    assert asked["questions"]["grade"]["criteria"][0].startswith("F: different")
    assert asked["state"]["agent"] == {
        "decision": "decline",
        "rationale": "Too late.",
        "section": "3. Trip Delay",
    }
    handler = asked["state"]["handler"]
    assert set(handler) == {"decision", "reason", "reference"}
    assert handler["reason"] in [decision["reason"] for decision in HANDLERS]


def test_an_undecided_claim_gets_an_f_without_asking(client, judge_stand_in):
    found = graded(client, decided(client, "Too late.", None, None, None, None))
    assert len(judge_stand_in.asked) == 1
    letters = sorted(claim["grade"]["letter"] for claim in found["claims"])
    assert letters == ["B", "F", "F", "F", "F"]
    assert found["measures"]["grade"] == "0.40"


def test_a_claim_the_judge_cannot_grade_is_left_out_of_the_average(
    client, judge_stand_in
):
    broken = {"error": {"code": 500, "message": "Down"}}
    judge_stand_in.reply = grading_by_rationale(
        {
            "Best.": (200, answer(3.0, (0, 0, 0, 1))),
            "Weak.": (200, answer(1.0, (0, 1, 0, 0))),
            "Fails.": (500, broken),
            "Odd.": (200, {**answer(), "answers": {}}),
        }
    )
    run = decided(client, "Best.", "Weak.", "Fails.", "Fails.", "Odd.")
    found = graded(client, run)
    assert found["measures"]["grade"] == "2.00"
    grades = [claim["grade"] for claim in found["claims"]]
    assert sum(grade is None for grade in grades) == 3
    # Each was asked once: the client doesn't try again.
    assert len(judge_stand_in.asked) == 5


def test_an_evaluation_with_no_graded_claim_has_no_grade(client, judge_stand_in):
    judge_stand_in.reply = lambda _: (503, {"error": {"code": 503, "message": "Busy"}})
    found = graded(client, decided(client, *["Too late."] * 5))
    assert found["measures"]["grade"] is None
    assert found["judge_cost"] == "0.000000"


def test_slow_calls_are_given_up_and_finishing_stays_under_twenty_seconds(
    client, judge_stand_in
):
    judge_stand_in.delay = 12
    run = decided(client, *["Too late."] * 25, tiny=False)
    started = time.monotonic()
    found = graded(client, run)
    taken = time.monotonic() - started
    assert 10 <= taken < 20
    assert len(judge_stand_in.asked) == 25
    assert [claim["grade"] for claim in found["claims"]] == [None] * 25


@pytest.fixture
def connections_open_while_judging(client, judge_stand_in) -> list[int]:
    """How many database connections were open as each call reached the judge."""
    open_now = [0]
    seen: list[int] = []

    def reply(_: dict) -> tuple[int, dict]:
        seen.append(open_now[0])
        return 200, answer()

    engine = db.engine()
    event.listen(
        engine, "checkout", lambda *_: open_now.__setitem__(0, open_now[0] + 1)
    )
    event.listen(engine, "checkin", lambda *_: open_now.__setitem__(0, open_now[0] - 1))
    judge_stand_in.reply = reply
    return seen


def test_no_connection_is_held_while_the_judge_is_asked(
    client, connections_open_while_judging
):
    graded(client, decided(client, *["Too late."] * 5))
    assert connections_open_while_judging == [0] * 5


def test_other_requests_are_answered_while_the_judge_is_asked(client, judge_stand_in):
    answered: list[int] = []

    def reply(_: dict) -> tuple[int, dict]:
        answered.append(client.get("/api/claims").status_code)
        return 200, answer()

    run = decided(client, *["Too late."] * 5)
    judge_stand_in.reply = reply
    graded(client, run)
    assert answered == [200] * 5


def test_the_judges_cost_is_apart_from_the_claim_agents(client):
    run = decided(client, *["Too late."] * 5)
    spend(client, run["run_id"], run["claim_ids"][0], "0.0050", 1000)
    found = graded(client, run)
    assert found["judge_cost"] == "0.000100"
    assert found["measures"]["cost_per_claim"] == "0.001000"


def test_a_free_model_is_not_judged(client, judge_stand_in, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    found = graded(client, decided(client, "Too late.", None, None, None, None))
    assert judge_stand_in.asked == []
    assert found["measures"]["grade"] is None


def test_a_stopped_evaluation_is_not_graded(client, judge_stand_in):
    run = decided(client, *["Too late."] * 5)
    stop(client)
    assert finish(client, run["run_id"]).status_code == 409
    assert judge_stand_in.asked == []
    found = evaluation(client, run["run_id"])
    assert [claim["grade"] for claim in found["claims"]] == [None] * 5


def test_no_operation_of_the_claim_agent_gives_a_handlers_reason(client):
    run = create(client, **SETTINGS)
    copy = run["claim_ids"][0]
    agent_answer(client, copy, None)
    claim = client.get(f"/api/claims/{copy}").json()
    replies = [
        client.get("/api/claims"),
        client.get(f"/api/claims/{copy}"),
        client.get(f"/api/claims/{copy}/steps"),
        client.get(f"/api/policies/{claim['policy_id']}"),
        client.get(f"/api/customers/{claim['customer_id']}"),
        client.get("/api/configurations/current"),
        client.get(f"/api/runs/{run['run_id']}/configuration"),
        client.get("/api/documents/claims_manual/contents"),
        finish(client, run["run_id"]),
        client.get(f"/api/evaluations/{run['run_id']}"),
    ]
    text = " ".join(reply.text for reply in replies)
    assert all(reply.is_success for reply in replies)
    assert [d["claim_id"] for d in HANDLERS if d["reason"] in text] == []
    assert '"reason"' not in text.replace('"reason":"The claim agent', "")
    assert '"reference"' not in text
