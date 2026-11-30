"""What the improver reads: the evaluation set's mistakes, and of the held-out set
only scores."""

from sqlalchemy import select

from backend import db, schema
from backend.data import load_json
from backend.tests.playing_the_service import (
    approved_change,
    create_round,
    improving,
    recorded,
    run_planned,
)

HELD_OUT = load_json("evals/held_out_decisions.json")
EVALUATION = load_json("evals/decisions.json")


def results(client, round_id: str):
    return client.get(f"/api/runs/rounds/{round_id}/results")


def held_out_copies() -> list[str]:
    """The ids of every copy that any evaluation of the held-out set made."""
    query = (
        select(schema.run_claims.c.claim_id)
        .join(schema.runs, schema.runs.c.run_id == schema.run_claims.c.run_id)
        .where(schema.runs.c.set_name == "held_out")
    )
    with db.engine().connect() as conn:
        return list(conn.scalars(query))


def held_out_secrets() -> list[str]:
    """Everything of the held-out set that says which claims it holds or how the
    handlers decided them. A reference that the evaluation set also has says
    nothing of it."""
    shared = {decision["reference"] for decision in EVALUATION}
    return [
        *[decision["claim_id"] for decision in HELD_OUT],
        *[decision["reason"] for decision in HELD_OUT],
        *{d["reference"] for d in HELD_OUT if d["reference"] not in shared},
        *held_out_copies(),
    ]


def test_it_holds_the_current_version_its_scores_and_its_mistakes(client):
    round_id = improving(client, right=15)
    found = results(client, round_id).json()
    assert found["current_version"]["version"] == 1
    assert found["evaluation_scores"]["runs"] == 1
    assert found["held_out_scores"]["accuracy"] == "0.6000"
    wrong = found["evaluation_set"]["wrong"]
    assert len(wrong) == 10
    first = wrong[0]
    handler = {d["claim_id"]: d for d in EVALUATION}[first["claim_id"]]
    assert first["handler"]["reason"] == handler["reason"]
    assert first["handler"]["reference"] == handler["reference"]
    assert first["agent"]["rationale"].startswith("Made-up reason")
    assert first["judge"]["letter"] == "B"
    assert first["summary"]
    least = found["evaluation_set"]["explained_least_well"]
    assert len(least) == 5
    assert not {c["claim_id"] for c in least} & {c["claim_id"] for c in wrong}
    assert found["earlier_rounds"] == []
    assert found["objectives_on_the_held_out_set"] == {"accuracy": "0.6", "grade": "1"}
    assert found["noise"]["accuracy"] == "0.1"
    assert found["tolerance"]["cost_per_claim"] == "1"
    assert "at least one measure improves" in found["rule"]
    assert (found["spending_limit"], found["left_to_spend"]) == ("0.50", "0.423500")
    assert [m["model"] for m in found["models_allowed"]][0] == "openai/gpt-6-luna"


def test_it_holds_nothing_of_the_held_out_set_but_its_scores(client):
    first = approved_change(client, right=15)
    run_planned(client, first, "version", right=22)
    recorded(client, first, "verdict")
    recorded(client, first, "finish", {"reason": "Done."})
    second = create_round(client)["round_id"]
    run_planned(client, second, "first", right=20)
    reply = results(client, second)
    assert reply.status_code == 200
    assert len(held_out_copies()) == 100
    assert [s for s in held_out_secrets() if s in reply.text] == []
    found = reply.json()
    assert found["current_version"]["version"] == 2
    (earlier,) = found["earlier_rounds"]
    assert (earlier["version"], earlier["kept"]) == (2, True)
    assert earlier["held_out_after"]["accuracy"] == "0.8800"


def test_before_any_evaluation_there_are_no_scores_or_mistakes(client):
    round_id = create_round(client)["round_id"]
    found = results(client, round_id).json()
    assert found["evaluation_scores"] is None
    assert found["evaluation_set"] == {"wrong": [], "explained_least_well": []}
    assert results(client, "round-none").status_code == 404
