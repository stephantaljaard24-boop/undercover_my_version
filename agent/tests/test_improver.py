"""The improver at work in a round, on a stub model, a stub claim model and the judge's
stand-in."""

import json

import pytest

from agent import improver
from agent.harness import graphs
from agent.harness.model import ModelChoice
from agent.round_work import Answer
from agent.tests.rounds import (
    APPROVED,
    SECOND,
    Handlers,
    Improver,
    already_scored,
    asks,
    begin,
    change_settings,
    fixed_times,
    proposes_change,
    route,
    says,
    stop,
    view,
    working,
)
from agent.undercover import claim_agent
from backend.data import instructions, load_json
from backend.tests.playing_the_service import record
from backend.tests.test_improver_results import held_out_secrets

REJECTED = Answer("Dana Whitfield", False, "Too vague: say what care means.")
FOUR = ["read_results", "propose_change", "run_evaluation", "propose_recipe"]


@pytest.fixture(autouse=True)
def timed_alike(monkeypatch):
    fixed_times(monkeypatch)


def told(llm) -> list[str]:
    """What the improver's tools answered it, by the end."""
    return [m.text for m in llm.seen[-1] if m.type == "tool"]


def versions(client) -> dict[int, str]:
    return {
        v["version"]: v["standing"] for v in client.get(route("list_versions")).json()
    }


def test_a_round_from_the_first_evaluations_to_a_new_recipe(client, saver, monkeypatch):
    tagged: list[list[str]] = []
    run_graph = claim_agent.run_graph

    def noting(*args, **kwargs):
        tagged.append(kwargs["tags"])
        return run_graph(*args, **kwargs)

    monkeypatch.setattr(claim_agent, "run_graph", noting)
    claims_model = Handlers()
    recipe = "1. Read the results.\n2. Fix the largest mistake first."
    llm = Improver(
        messages=iter(
            [
                asks("read_results"),
                proposes_change(),
                asks("run_evaluation"),
                asks("propose_recipe", recipe=recipe, reason="One thing at a time."),
                says("I tried one version."),
            ]
        )
    )
    round_id = begin(working(client, saver, llm, claims_model))
    waiting = view(client, round_id)
    assert waiting["stage"] == "change_waiting"
    assert [e["version"] for e in waiting["evaluations"]] == [1, 1, 1]
    assert not any(text.startswith(SECOND) for text in claims_model.instructed)
    assert versions(client) == {1: "current"}

    # A service that has restarted carries the waiting round on from its saver.
    restarted = working(client, saver, llm, claims_model)
    restarted.record(round_id, 1, APPROVED)
    restarted.resume(round_id, APPROVED)
    judged = view(client, round_id)
    assert (judged["stage"], judged["kept"]) == ("recipe_waiting", True)
    assert judged["why"] == "Accuracy improved."
    assert [e["version"] for e in judged["evaluations"][3:]] == [2, 2, 2]
    assert [e["set_name"] for e in judged["evaluations"][3:]] == [
        "evaluation",
        "held_out",
        "held_out",
    ]
    second = [t for t in claims_model.instructed if t.startswith(SECOND)]
    assert len(second) == 75
    assert versions(client) == {1: "kept", 2: "current"}

    restarted.record(round_id, 2, APPROVED)
    restarted.resume(round_id, APPROVED)
    ended = view(client, round_id)
    assert (ended["stage"], ended["new_recipe"]) == ("finished", 2)
    assert ended["ending"] == "The improver finished."
    assert client.get(route("list_recipes")).json()[0]["text"] == recipe
    # The improver's calls and every claim's and grade's cost are the round's.
    assert float(ended["cost"]) > 0.005 + 150 * 0.0001

    evaluated = told(llm)[2]
    assert evaluated.startswith("Kept version 2: Accuracy improved.")
    assert [s for s in held_out_secrets() if s in evaluated] == []
    assert all(s not in told(llm)[0] for s in held_out_secrets())
    # Every claim of the round's evaluations is tagged with the round too.
    assert len(tagged) == 150
    assert all(tags[-1] == round_id for tags in tagged)
    # Neither the dispatcher nor a claim agent saved into the improver's thread.
    thread = {"configurable": {"thread_id": round_id}}
    saved = list(saver.list(thread))
    assert saved
    assert {c.config["configurable"]["checkpoint_ns"] for c in saved} == {""}


def test_a_rejection_reaches_the_model_which_may_propose_again(client, saver):
    already_scored(client)
    llm = Improver(
        messages=iter([proposes_change(), proposes_change("Better."), says()])
    )
    work = working(client, saver, llm)
    round_id = begin(work)
    assert view(client, round_id)["stage"] == "change_waiting"
    work.record(round_id, 1, REJECTED)
    work.resume(round_id, REJECTED)
    again = view(client, round_id)
    assert again["stage"] == "change_waiting"
    assert [p["approved"] for p in again["proposals"]] == [False, None]
    assert REJECTED.reason in told(llm)[0]
    assert versions(client) == {1: "current"}


@pytest.mark.parametrize("changes", [{"model": "openai/gpt-9"}, {"effort": "high"}])
def test_a_proposal_outside_the_models_allowed_goes_back_to_the_improver(
    client, saver, changes
):
    already_scored(client)
    llm = Improver(messages=iter([proposes_change(**changes), says()]))
    round_id = begin(working(client, saver, llm))
    ended = view(client, round_id)
    assert (ended["stage"], ended["proposals"]) == ("finished", [])
    assert "isn't allowed" in told(llm)[0]
    assert versions(client) == {1: "current"}


def test_a_second_change_goes_back_to_the_improver(client, saver):
    already_scored(client)
    llm = Improver(
        messages=iter([proposes_change(), proposes_change("Another."), says("Enough.")])
    )
    work = working(client, saver, llm)
    round_id = begin(work)
    work.record(round_id, 1, APPROVED)
    work.resume(round_id, APPROVED)
    ended = view(client, round_id)
    assert (ended["stage"], len(ended["proposals"])) == ("finished", 1)
    assert "already tried a version" in told(llm)[1]
    # Approved and never evaluated, so rolled back.
    assert (ended["kept"], versions(client)[2]) == (False, "rolled_back")


def test_an_evaluation_with_nothing_new_to_try_says_so(client, saver):
    already_scored(client)
    llm = Improver(messages=iter([asks("run_evaluation"), says()]))
    round_id = begin(working(client, saver, llm))
    assert told(llm) == ["There's no new version to evaluate. Propose a change first."]
    ended = view(client, round_id)
    assert ended["ending"] == "The improver finished without trying a version."
    assert ended["tried_version"] is None


def test_it_has_four_tools_and_calls_one_at_a_time(client, saver):
    already_scored(client)
    llm = Improver(messages=iter([says()]))
    begin(working(client, saver, llm))
    tools, settings = llm.bound[0]
    assert tools == FOUR
    assert settings["parallel_tool_calls"] is False
    system = llm.seen[0][0].text
    assert instructions("recipe.md") in system
    assert "{recipe}" not in system


def test_its_own_model_is_luna_at_medium_effort(client, saver, monkeypatch):
    already_scored(client)
    built = []

    def build(choice, timeout):
        built.append((choice, timeout))
        return Improver(messages=iter([says()]))

    monkeypatch.setattr("agent.round_work.chat_model", build)
    monkeypatch.delenv("MODEL_NAME", raising=False)
    work = working(client, saver, Improver(messages=iter([])))
    work.llm = None
    begin(work)
    assert built == [(ModelChoice("openai/gpt-6-luna", "medium"), 300)]


def test_it_stops_at_thirty_model_calls(client, saver):
    already_scored(client)
    llm = Improver(messages=iter([asks("read_results") for _ in range(40)]))
    round_id = begin(working(client, saver, llm))
    ended = view(client, round_id)
    assert ended["ending"] == improver.LIMITED
    assert len(llm.seen) == graphs.MODEL_CALL_LIMIT == 30
    assert ended["cost"] != "0.000000"


def test_a_spent_round_makes_no_more_improver_calls(client, saver):
    already_scored(client)
    llm = Improver(messages=iter([asks("read_results"), says()]))
    work = working(client, saver, llm)
    round_id = work.open("Dana Whitfield")
    use = {"input_tokens": 1, "output_tokens": 1, "cost": "0.50"}
    record(client, round_id, "model-calls", use)
    work.begin(round_id)
    ended = view(client, round_id)
    assert (ended["stage"], ended["ending"]) == ("finished", improver.SPENT)
    assert llm.seen == []


def test_a_round_that_cannot_afford_its_first_evaluations_finishes(client, saver):
    already_scored(client)
    change_settings(client, round_limit="0.01")
    # Version 1's evaluations from the earlier round are what a claim costs, so a
    # round on a version with none left to run still starts the improver.
    llm = Improver(messages=iter([proposes_change(), asks("run_evaluation"), says()]))
    work = working(client, saver, llm)
    round_id = begin(work)
    work.record(round_id, 1, APPROVED)
    work.resume(round_id, APPROVED)
    ended = view(client, round_id)
    assert told(llm)[1].startswith("Refused (409): The evaluations could cost")
    assert (ended["kept"], versions(client)[2]) == (False, "rolled_back")
    assert len(ended["evaluations"]) == 0


def test_a_stopped_round_makes_no_more_improver_calls(client, saver):
    already_scored(client)
    llm = Improver(messages=iter([proposes_change(), says()]))
    work = working(client, saver, llm)
    round_id = begin(work)
    stop(client, round_id)
    calls = len(llm.seen)
    work.resume(round_id, APPROVED)
    assert len(llm.seen) == calls
    assert view(client, round_id)["stage"] == "stopped"
    assert versions(client) == {1: "current"}


def test_claims_of_a_stopped_round_make_no_more_model_calls(client, saver):
    stopped: set[str] = set()

    class StoppedByDana(Handlers):
        """A handler stops the round during the first claim's first call, and the
        backend tells the service."""

        def _generate(self, messages, *args, **kwargs):
            reply = super()._generate(messages, *args, **kwargs)
            if not stopped:
                listed = client.get(route("list_rounds")).json()
                round_id = listed[0]["round_id"]
                stop(client, round_id)
                stopped.add(round_id)
            return reply

    llm = Improver(messages=iter([]))
    work = working(client, saver, llm, StoppedByDana(), stopped)
    change_settings(client, agents=1)
    round_id = begin(work)
    found = view(client, round_id)
    assert (found["stage"], len(found["evaluations"])) == ("stopped", 1)
    assert found["evaluations"][0]["status"] == "stopped"
    # One call, which the stop came during: no claim made a second, none started.
    assert float(found["cost"]) == pytest.approx(0.0001)
    assert llm.seen == []


def test_work_that_fails_stops_the_round_with_the_reason(client, saver):
    already_scored(client)
    # A stub with no replies fails as a model that is down would.
    work = working(client, saver, Improver(messages=iter([])))
    round_id = work.open("Dana Whitfield")
    with pytest.raises(RuntimeError, match="model is down"):
        work.begin(round_id)
    ended = view(client, round_id)
    assert ended["stage"] == "stopped"
    assert ended["ending"] == ("The round's work failed: RuntimeError: model is down")


def test_the_improver_reads_the_results_the_backend_gives(client, saver):
    already_scored(client)
    llm = Improver(messages=iter([asks("read_results"), says()]))
    begin(working(client, saver, llm))
    read = json.loads(told(llm)[0])
    assert read["current_version"]["instructions"] == instructions("claim.md")
    wrong = read["evaluation_set"]["wrong"]
    handlers = {d["claim_id"]: d for d in load_json("evals/decisions.json")}
    assert wrong[0]["handler"]["reason"] == handlers[wrong[0]["claim_id"]]["reason"]
