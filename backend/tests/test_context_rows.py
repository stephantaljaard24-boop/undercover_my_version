"""What seeding loads from the context layer, and what the app then serves."""

import json
from decimal import Decimal

from sqlalchemy import select

from backend import context_rows, db, schema
from backend.documents import StoredDocument, with_contents
from backend.store import documents, payout_rules
from backend.tests.agents_key import AGENTS_HEADERS


def test_seeding_loads_the_payout_rules_from_the_plans_file(client):
    with db.engine().connect() as conn:
        rules = payout_rules.current(conn)
    assert [plan.plan for plan in rules.plans] == ["economy", "premium", "first"]
    premium = rules.plans[1]
    assert premium.deductible == Decimal("50.00")
    assert premium.per_item_limit == Decimal("300.00")
    assert rules.deductible_applies_to == ["baggage", "emergency_medical"]
    assert rules.electronics_per_item_limit == Decimal("1200.00")
    assert rules == context_rows.payout_rules()


def test_seeding_loads_both_documents_with_their_versions_and_contents(client):
    with db.engine().connect() as conn:
        stored = documents.all_documents(conn)
        rows = conn.execute(select(schema.documents)).mappings().all()
        manual = documents.version_of(conn, "claims_manual")
    assert [(d.name, d.version) for d in stored] == [
        ("policy_wording", "2026.1"),
        ("claims_manual", "2026.2"),
    ]
    assert manual == "2026.2"
    assert all(row["text"].lstrip().startswith("# UnderCover") for row in rows)
    manual_contents = stored[1].contents.splitlines()
    assert manual_contents[0] == "1. Purpose and scope"
    assert "14. Records" in manual_contents
    assert not any("source:" in row["text"] for row in rows)


def test_the_served_configuration_ends_with_both_contents_and_the_version_does_not(
    client,
):
    served = client.get("/api/configurations/current").json()["instructions"]
    stored = client.get("/api/versions").json()[0]["instructions"]
    assert "Contents of the policy wording, version 2026.1" in served
    assert served.rstrip().endswith("14. Records")
    assert "Contents of the" not in stored
    assert served.startswith(stored.rstrip())
    run = client.post(
        "/api/runs/dispatches",
        json={"agents": 3, "version": 1, "model": "m", "effort": "low"},
        headers=AGENTS_HEADERS,
    ).json()
    in_run = client.get(f"/api/runs/{run['run_id']}/configuration").json()
    assert in_run["instructions"] == served


def test_the_contents_follow_the_instructions_in_each_documents_turn():
    ends = with_contents(
        "Instructions.\n",
        [
            StoredDocument(name="policy_wording", version="1", contents="1. One"),
            StoredDocument(name="claims_manual", version="2", contents="1. Uno"),
        ],
    )
    assert ends == (
        "Instructions.\n\n"
        "## Contents of the policy wording, version 1\n\n1. One\n\n"
        "## Contents of the claims manual, version 2\n\n1. Uno\n"
    )


def test_a_payout_is_worked_out_from_the_loaded_rules_not_the_data_files(client):
    with db.engine().begin() as conn:
        rules = payout_rules.current(conn).model_dump_json()
        changed = json.loads(rules)
        changed["plans"][1]["per_item_limit"] = "100.00"
        conn.execute(
            schema.payout_rules.update().values(data=json.dumps(changed)),
        )
    line = {
        "description": "Suitcase",
        "amount": "239.99",
        "kind": "item",
        "quantity": 1,
        "nights": 0,
        "hours": 0,
    }
    body = {"benefit": "baggage", "lines": [line], "paid_by_others": "0.00"}
    answer = client.post("/api/claims/CLM-1001/payout-calculation", json=body)
    assert answer.json()["calculation"][0]["step"] == "Suitcase, limited to $100.00"
