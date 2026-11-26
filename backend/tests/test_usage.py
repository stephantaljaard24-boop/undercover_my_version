import pytest
from sqlalchemy import select

from backend import db, schema

CALL = {
    "run_id": "dispatch-1a2b3c4d",
    "input_tokens": 1200,
    "output_tokens": 80,
    "cost": "0.00043238",
}
WORK = {"run_id": "dispatch-1a2b3c4d", "milliseconds": 5300}
RECORDS = {"model-calls": CALL, "work-time": WORK}


def rows(table):
    with db.engine().connect() as conn:
        return [dict(row) for row in conn.execute(select(table)).mappings()]


def record(client, kind, body, claim_id="CLM-1001"):
    return client.post(f"/api/claims/{claim_id}/{kind}", json=body)


def test_a_model_call_is_stored_with_its_cost_exact(client):
    assert record(client, "model-calls", CALL).json() == CALL
    assert rows(schema.model_calls) == [{"id": 1, "claim_id": "CLM-1001", **CALL}]


def test_a_stretch_of_work_is_stored(client):
    assert record(client, "work-time", WORK).json() == WORK
    assert rows(schema.work_times) == [{"id": 1, "claim_id": "CLM-1001", **WORK}]


@pytest.mark.parametrize("kind", RECORDS)
def test_work_outside_a_run_has_no_run(client, kind):
    body = {**RECORDS[kind], "run_id": None}
    assert record(client, kind, body).json()["run_id"] is None


@pytest.mark.parametrize("kind", RECORDS)
def test_usage_of_an_unknown_claim_is_404(client, kind):
    assert record(client, kind, RECORDS[kind], "CLM-0000").status_code == 404


@pytest.mark.parametrize("kind", RECORDS)
def test_every_field_is_required(client, kind):
    body = RECORDS[kind]
    for field in body:
        missing = {name: value for name, value in body.items() if name != field}
        assert record(client, kind, missing).status_code == 422, field


@pytest.mark.parametrize(
    ("kind", "change"),
    [
        ("model-calls", {"cost": "-0.01"}),
        ("model-calls", {"input_tokens": -1}),
        ("work-time", {"milliseconds": -1}),
    ],
)
def test_nothing_used_is_below_zero(client, kind, change):
    assert record(client, kind, {**RECORDS[kind], **change}).status_code == 422
