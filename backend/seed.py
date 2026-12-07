"""Load the database from data/. Run `uv run -m backend.seed` to reset it."""

import json
from datetime import UTC, datetime

from sqlalchemy import insert

from backend import context_rows, platform_settings, schema
from backend.data import instructions, load_json
from backend.db import describe, engine, reset_schema

# The claim agent's model and effort in the first version of its configuration.
FIRST_MODEL = "openai/gpt-6-luna"
FIRST_EFFORT = "low"


# What the queue holds beside data/claims.json: the security team's claim, which has
# no handler's decision seeded, so no evaluation set takes it.
SECURITY = "security/"


def queue_file(name: str) -> list[dict]:
    """A file of the queue's records, and the security team's beside it."""
    return load_json(name) + load_json(SECURITY + name)


def rows(key: str, records: list[dict]) -> list[dict]:
    """Each record as a row of its id and its data."""
    return [{key: r[key], "data": json.dumps(r, default=str)} for r in records]


# The handlers' decisions on each labelled set.
DECISIONS = {
    "evaluation": "evals/decisions.json",
    "held_out": "evals/held_out_decisions.json",
}


def decision_rows() -> list[dict]:
    """What an evaluation is scored and graded against: each set's decisions."""
    return [
        {
            "set_name": set_name,
            "claim_id": decided["claim_id"],
            "decision": decided["decision"],
            "payout": str(decided["payout"]),
            "tiny": decided["tiny"],
            "reason": decided["reason"],
            "reference": decided["reference"],
        }
        for set_name, file in DECISIONS.items()
        for decided in load_json(file)
    ]


def handler_rows() -> list[dict]:
    """The handlers, each email in lower case, as a sign-in is matched."""
    return [{**h, "email": h["email"].lower()} for h in load_json("handlers.json")]


def first_version() -> dict:
    """Version 1: the claim agent's instructions file, on its first model."""
    return {
        "instructions": instructions("claim.md"),
        "model": FIRST_MODEL,
        "effort": FIRST_EFFORT,
        "kept": True,
        "reason": "The claim agent as it was when versions began.",
        "created_at": datetime.now(UTC).isoformat(),
    }


def first_recipe() -> dict:
    return {
        "text": instructions("recipe.md"),
        "reason": "The recipe the improver starts with.",
        "created_at": datetime.now(UTC).isoformat(),
    }


def first_settings() -> dict:
    """The starting settings, which nobody has changed."""
    return {
        "data": platform_settings.starting().model_dump_json(),
        "changed_at": datetime.now(UTC).isoformat(),
    }


def seed() -> None:
    """Replace everything in the database with the starting queue."""
    claims = rows("claim_id", queue_file("claims.json"))
    reset_schema()
    with engine().begin() as conn:
        conn.execute(
            insert(schema.claims), [{**claim, "status": "waiting"} for claim in claims]
        )
        conn.execute(
            insert(schema.policies), rows("policy_id", queue_file("policies.json"))
        )
        conn.execute(
            insert(schema.customers), rows("customer_id", queue_file("customers.json"))
        )
        held_out = load_json("evals/held_out_claims.json")
        conn.execute(insert(schema.held_out_claims), rows("claim_id", held_out))
        conn.execute(insert(schema.handler_decisions), decision_rows())
        conn.execute(insert(schema.handlers), handler_rows())
        conn.execute(insert(schema.documents), context_rows.document_rows())
        rules = context_rows.payout_rules().model_dump_json()
        conn.execute(insert(schema.payout_rules).values(id=1, data=rules))
        conn.execute(insert(schema.versions).values(first_version()))
        conn.execute(insert(schema.recipes).values(first_recipe()))
        conn.execute(insert(schema.settings).values(first_settings()))
    print(f"Loaded {len(claims)} claims into {describe()}")


if __name__ == "__main__":
    seed()
