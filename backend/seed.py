"""Load the database from data/. Run `uv run -m backend.seed` to reset it."""

import json

from sqlalchemy import insert

from backend import schema
from backend.data import load_json
from backend.db import describe, engine, reset_schema


def rows(key: str, records: list[dict]) -> list[dict]:
    """Each record as a row of its id and its data."""
    return [{key: r[key], "data": json.dumps(r, default=str)} for r in records]


# The handlers' decisions on each labelled set.
DECISIONS = {
    "evaluation": "evals/decisions.json",
    "held_out": "evals/held_out_decisions.json",
}


def decision_rows() -> list[dict]:
    """What an evaluation is scored against: each set's decisions and payouts."""
    return [
        {
            "set_name": set_name,
            "claim_id": decided["claim_id"],
            "decision": decided["decision"],
            "payout": str(decided["payout"]),
            "tiny": decided["tiny"],
        }
        for set_name, file in DECISIONS.items()
        for decided in load_json(file)
    ]


def handler_rows() -> list[dict]:
    """The handlers, each email in lower case, as a sign-in is matched."""
    return [{**h, "email": h["email"].lower()} for h in load_json("handlers.json")]


def seed() -> None:
    """Replace everything in the database with the starting queue."""
    claims = rows("claim_id", load_json("claims.json"))
    reset_schema()
    with engine().begin() as conn:
        conn.execute(
            insert(schema.claims), [{**claim, "status": "waiting"} for claim in claims]
        )
        conn.execute(
            insert(schema.policies), rows("policy_id", load_json("policies.json"))
        )
        conn.execute(
            insert(schema.customers), rows("customer_id", load_json("customers.json"))
        )
        held_out = load_json("evals/held_out_claims.json")
        conn.execute(insert(schema.held_out_claims), rows("claim_id", held_out))
        conn.execute(insert(schema.handler_decisions), decision_rows())
        conn.execute(insert(schema.handlers), handler_rows())
    print(f"Loaded {len(claims)} claims into {describe()}")


if __name__ == "__main__":
    seed()
