"""Plays the agent's service in a round of improvement, through the API, with made-up
answers and costs."""

from datetime import UTC, datetime

from sqlalchemy import insert, update

from backend import db, schema
from backend.store import answers, runs

LUNA = "openai/gpt-6-luna"


def create_round(client, handler: str = "Dana Whitfield") -> dict:
    response = client.post("/api/runs/rounds", json={"handler": handler})
    assert response.status_code == 200, response.text
    return response.json()


def record(client, round_id: str, path: str, body: object = None):
    return client.post(f"/api/runs/rounds/{round_id}/{path}", json=body)


def recorded(client, round_id: str, path: str, body: object = None) -> dict:
    response = record(client, round_id, path, body)
    assert response.status_code == 200, response.text
    return response.json()


def shown(client, round_id: str) -> dict:
    return client.get(f"/api/rounds/{round_id}").json()


def new_evaluation(client, round_id: str, version: int, set_name: str) -> dict:
    body = {
        "agents": 5,
        "version": version,
        "model": LUNA,
        "effort": "low",
        "set_name": set_name,
        "tiny": False,
        "round_id": round_id,
    }
    response = client.post("/api/runs/evaluations", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def work(client, run: dict, right: int, cost: str = "0.001", millis: int = 1000):
    """Decide every copy, `right` of them as the handler did, record what each cost,
    and finish the evaluation. The answers are written in one go, which is quick."""
    with db.engine().begin() as conn:
        evaluation = runs.evaluation(conn, run["run_id"])
        decided = answers.decisions(conn, evaluation.set_name, False)
        handlers = {d.claim_id: d for d in decided}
        notes = runs.copy_notes(conn, run["run_id"])
        worked = []
        for index, claim_id in enumerate(run["claim_ids"]):
            handler = handlers[notes[claim_id].original_id]
            verdict, payout = handler.decision, str(handler.payout)
            if index >= right:
                # A wrong answer: refer what wasn't, and decline the referrals.
                verdict = "decline" if verdict == "refer" else "refer"
                payout = "0.00"
            worked.append({"claim_id": claim_id, "decision": verdict, "payout": payout})
        started = datetime.now(UTC).isoformat()
        conn.execute(
            update(schema.claims)
            .where(schema.claims.c.claim_id.in_(run["claim_ids"]))
            .values(status="decided", started_at=started)
        )
        decisions = [
            {
                **answer,
                "explanation": f"Made-up reason for {answer['claim_id']}.",
                "policy_section": "3. Trip Delay",
                "approval_limit": "1000.00",
                "decided_by": "UnderCover Agent, version 1",
                "decided_at": started,
                "manual_version": "2026.2",
            }
            for answer in worked
        ]
        conn.execute(insert(schema.decisions), decisions)
        used = [{"claim_id": c, "run_id": run["run_id"]} for c in run["claim_ids"]]
        conn.execute(
            insert(schema.model_calls),
            [{**u, "input_tokens": 1, "output_tokens": 1, "cost": cost} for u in used],
        )
        conn.execute(
            insert(schema.work_times), [{**u, "milliseconds": millis} for u in used]
        )
    response = client.post(f"/api/runs/{run['run_id']}/finish")
    assert response.status_code == 200, response.text
    return response.json()


def run_planned(client, round_id: str, purpose: str, right: int = 20, **spent) -> dict:
    """Plan the round's next evaluations, and work each of them."""
    plan = recorded(client, round_id, "plan", {"purpose": purpose})
    for set_name in plan["sets"]:
        version = plan["configuration"]["version"]
        work(
            client,
            new_evaluation(client, round_id, version, set_name),
            right,
            **spent,
        )
    return plan


def improving(client, right: int = 15) -> str:
    """A new round whose first evaluations are done, with the improver at work."""
    round_id = create_round(client)["round_id"]
    run_planned(client, round_id, "first", right)
    recorded(client, round_id, "stage", {"stage": "improving"})
    return round_id


def change(**changes) -> dict:
    return {
        "instructions": "Decide the claim with great care.",
        "model": LUNA,
        "effort": "medium",
        "reason": "Care should help.",
        **changes,
    }


def decide(client, round_id: str, number: int, approved: bool, reason: str = ""):
    body = {"approved": approved, "handler": "Dana Whitfield", "reason": reason}
    return record(client, round_id, f"proposals/{number}/decision", body)


def approved_change(client, right: int = 15) -> str:
    """A round with a change approved and saved as version 2, not yet evaluated."""
    round_id = improving(client, right)
    number = recorded(client, round_id, "proposals/change", change())["number"]
    assert decide(client, round_id, number, True).status_code == 200
    recorded(client, round_id, "version")
    return round_id
