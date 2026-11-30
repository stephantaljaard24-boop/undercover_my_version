"""The versions of the configuration and the recipe, and what each changed."""

from datetime import UTC, datetime

from sqlalchemy import insert

from backend import db, diffs, schema
from backend.data import instructions
from backend.tests.test_runs import create

CONFIGURATION = {"version", "instructions", "model", "effort"}


def add_version(kept: bool | None, **values) -> None:
    """A later version, as a round of improvement leaves one."""
    with db.engine().connect() as conn:
        conn.execute(
            insert(schema.versions).values(
                instructions="Decide carefully.",
                model="openai/gpt-6-luna",
                effort="medium",
                kept=kept,
                reason="A made-up change.",
                proposed_by="The improver",
                approved_by="Dana Whitfield",
                created_at=datetime.now(UTC).isoformat(),
                based_on=1,
                **values,
            )
        )
        conn.commit()


def standings(client) -> dict[int, str]:
    return {v["version"]: v["standing"] for v in client.get("/api/versions").json()}


def test_version_1_is_the_claim_agent_as_it_was(client):
    (first,) = client.get("/api/versions").json()
    assert first["version"] == 1
    assert first["instructions"] == instructions("claim.md")
    assert (first["model"], first["effort"]) == ("openai/gpt-6-luna", "low")
    assert (first["standing"], first["changed"], first["based_on"]) == (
        "current",
        [],
        None,
    )
    assert first["approved_by"] is None
    assert "over the approval limit" in first["instructions"]


def test_recipe_1_is_the_labs_recipe(client):
    (first,) = client.get("/api/recipes").json()
    assert first["version"] == 1
    assert first["text"] == instructions("recipe.md")
    assert first["text"].startswith("1. Call read_results to see how")
    assert "Keep this as the last step of the new recipe." in first["text"]


def test_the_current_configuration_holds_no_score(client):
    current = client.get("/api/configurations/current").json()
    assert set(current) == CONFIGURATION
    run_id = create(client).json()["run_id"]
    assert client.get(f"/api/runs/{run_id}/configuration").json() == current
    assert client.get("/api/runs/dispatch-none/configuration").status_code == 404
    assert client.get("/api/instructions/claim").status_code == 404


def test_the_current_version_is_the_newest_one_kept(client):
    add_version(kept=False)
    add_version(kept=True)
    add_version(kept=None)
    assert standings(client) == {
        1: "kept",
        2: "rolled_back",
        3: "current",
        4: "under_test",
    }
    assert client.get("/api/configurations/current").json()["version"] == 3


def test_a_version_says_what_it_changed_from_its_base(client):
    add_version(kept=True)
    newest = client.get("/api/versions").json()[0]
    assert newest["changed"] == ["instructions", "effort"]
    diff = client.get("/api/versions/2/diff").json()
    assert (diff["based_on"], diff["effort_before"], diff["effort_after"]) == (
        1,
        "low",
        "medium",
    )
    assert diff["lines"][-1] == {"change": "added", "text": "Decide carefully."}
    first = client.get("/api/versions/1/diff").json()
    assert {line["change"] for line in first["lines"]} == {"same"}
    assert client.get("/api/versions/9/diff").status_code == 404


def test_a_recipes_diff(client):
    first = client.get("/api/recipes/1/diff").json()
    assert (first["based_on"], len(first["lines"])) == (None, 5)
    assert client.get("/api/recipes/2/diff").status_code == 404


def test_a_run_names_a_version_that_exists(client):
    assert create(client, version=7).status_code == 404
    assert create(client).json()["version"] == 1


def test_a_diff_marks_each_line_worked_out_by_hand():
    before = "Read the claim.\nCheck the dates.\nDecide.\nExplain."
    after = "Read the claim.\nCheck every date.\nDecide.\nExplain.\nSign nothing."
    assert [(line.change, line.text) for line in diffs.compare(before, after)] == [
        ("same", "Read the claim."),
        ("removed", "Check the dates."),
        ("added", "Check every date."),
        ("same", "Decide."),
        ("same", "Explain."),
        ("added", "Sign nothing."),
    ]
