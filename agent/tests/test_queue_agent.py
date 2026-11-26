import pytest
from langchain_core.messages import AIMessage, ToolMessage

from agent.__main__ import main as cli
from agent.tests.stubs import ByClaimModel, Killed, call, decision_call, script
from agent.undercover import queue_agent
from agent.undercover.claim_agent import ClaimAgent
from backend.db import engine
from backend.store import claims, runs

DECLINE = {
    "decision": "decline",
    "payout": "0.00",
    "explanation": "The wording does not cover this.",
    "policy_section": "9. General exclusions",
}


def leave_decided(*claim_ids):
    with engine().connect() as conn:
        for claim_id in claim_ids:
            claims.set_status(conn, claim_id, "decided")


@pytest.fixture(autouse=True)
def two_waiting(backend):
    """Leave CLM-1001 and CLM-1002 waiting and the other claims decided."""
    leave_decided(*[f"CLM-{number}" for number in range(1003, 1026)])


def decide(_claim_id):
    """A helper's script: reply, then give the decision, a decline."""
    return [AIMessage(content="Not covered."), decision_call(**DECLINE)]


def todos(*items):
    return call("write_todos", todos=[{"text": t, "status": s} for t, s in items])


def status(backend, claim_id):
    return backend.claim(claim_id).status


def tool_texts(llm):
    return [
        message.text for message in llm.seen[-1] if isinstance(message, ToolMessage)
    ]


def test_a_full_run(backend, db, capsys, make_claims):
    llm = script(
        call("list_waiting_claims"),
        todos(("CLM-1001", "todo"), ("CLM-1002", "todo")),
        call("work_claim", claim_id="CLM-1001"),
        todos(("CLM-1001", "done"), ("CLM-1002", "in_progress")),
        call("work_claim", claim_id="CLM-1002"),
        todos(("CLM-1001", "done"), ("CLM-1002", "done")),
        call("finish_run", summary="Both claims declined."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(
        scripts={"CLM-1001": decide("CLM-1001"), "CLM-1002": decide("CLM-1002")}
    )
    summary = queue_agent.run_queue(backend, make_claims(helpers), llm=llm)
    assert summary == "Both claims declined."
    run = runs.current_run(db)
    assert run is not None
    assert run.finished is True
    assert run.claim_limit == 2
    assert run.summary == "Both claims declined."
    assert [(t.text, t.status) for t in run.todos] == [
        ("CLM-1001", "done"),
        ("CLM-1002", "done"),
    ]
    assert status(backend, "CLM-1001") == status(backend, "CLM-1002") == "decided"
    assert capsys.readouterr().out.splitlines() == [
        "CLM-1001: decline",
        "CLM-1002: decline",
        "Both claims declined.",
    ]
    assert "CLM-1001 | " in tool_texts(llm)[0]
    assert tool_texts(llm)[1] == "To-do list saved."


def test_the_cap_stops_the_run_starting_more_claims(backend, db, make_claims):
    llm = script(
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1002"),
        call("finish_run", summary="One claim worked."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(scripts={"CLM-1001": decide("CLM-1001")})
    queue_agent.run_queue(backend, make_claims(helpers), limit=1, llm=llm)
    assert status(backend, "CLM-1001") == "decided"
    assert status(backend, "CLM-1002") == "waiting"
    assert "cap of 1 claims is used up" in tool_texts(llm)[1]
    run = runs.current_run(db)
    assert run is not None
    assert run.claim_limit == 1
    assert run.finished is True


def test_one_bad_claim_does_not_stop_the_run(backend, make_claims):
    llm = script(
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1002"),
        call("finish_run", summary="One decided."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(scripts={"CLM-1002": decide("CLM-1002")})
    queue_agent.run_queue(backend, make_claims(helpers), limit=2, llm=llm)
    first, second = tool_texts(llm)[:2]
    assert first == "CLM-1001: failed (RuntimeError: model is down), back in the queue"
    assert second == "CLM-1002: decline"
    assert status(backend, "CLM-1001") == "waiting"
    assert status(backend, "CLM-1002") == "decided"


def test_a_failed_claim_is_tried_again_and_decided(backend, db, make_claims):
    down = [TimeoutError("timed out")] * 3
    llm = script(
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1001"),
        call("finish_run", summary="Retried once."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(scripts={"CLM-1001": [*down, *decide("CLM-1001")]})
    queue_agent.run_queue(backend, make_claims(helpers), limit=1, llm=llm)
    assert tool_texts(llm)[0].startswith("CLM-1001: failed (TimeoutError")
    assert tool_texts(llm)[1] == "CLM-1001: decline"
    assert status(backend, "CLM-1001") == "decided"
    assert claims.steps(db, "CLM-1001")[0].kind == "error"


def test_a_claim_that_fails_twice_is_left_for_a_handler(backend, make_claims):
    llm = script(
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1001"),
        todos(("CLM-1001", "left_for_handler")),
        call("work_claim", claim_id="CLM-1002"),
        call("finish_run", summary="One left for a handler."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(scripts={"CLM-1002": decide("CLM-1002")})
    queue_agent.run_queue(backend, make_claims(helpers), limit=2, llm=llm)
    texts = tool_texts(llm)
    assert (
        texts[1]
        == "CLM-1001: failed again (RuntimeError: model is down), left for a handler"
    )
    assert texts[2] == "Refused: CLM-1001 is needs_handler, not waiting."
    assert status(backend, "CLM-1001") == "needs_handler"
    assert status(backend, "CLM-1002") == "decided"


def test_finishing_is_refused_while_a_claim_is_missed(backend, db, make_claims):
    llm = script(
        call("finish_run", summary="Too early."),
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1002"),
        call("finish_run", summary="Both declined."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(
        scripts={"CLM-1001": decide("CLM-1001"), "CLM-1002": decide("CLM-1002")}
    )
    queue_agent.run_queue(backend, make_claims(helpers), llm=llm)
    texts = tool_texts(llm)
    assert texts[0] == (
        "Refused: still waiting and within the cap: CLM-1001, CLM-1002."
        " Work them first."
    )
    assert texts[3] == "Run finished."
    run = runs.current_run(db)
    assert run is not None
    assert run.summary == "Both declined."


def test_a_failed_claim_waiting_for_its_retry_blocks_the_finish(
    backend, db, make_claims
):
    llm = script(
        call("work_claim", claim_id="CLM-1001"),
        call("finish_run", summary="Too early."),
        AIMessage(content="Giving up."),
    )
    queue_agent.run_queue(backend, make_claims(ByClaimModel()), limit=1, llm=llm)
    assert tool_texts(llm)[1].startswith(
        "Refused: still waiting and within the cap: CLM-1001"
    )
    run = runs.current_run(db)
    assert run is not None
    assert run.summary == "Giving up."
    assert run.finished is True


def test_no_claim_is_decided_twice(backend, make_claims):
    llm = script(
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-0000"),
        call("finish_run", summary="Done."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(scripts={"CLM-1001": decide("CLM-1001")})
    queue_agent.run_queue(backend, make_claims(helpers), limit=1, llm=llm)
    texts = tool_texts(llm)
    assert texts[1] == "Refused: CLM-1001 is decided, not waiting."
    assert texts[2] == "Refused: CLM-0000 was not found."


def test_claims_are_worked_one_at_a_time(backend, make_claims):
    both = AIMessage(
        content="",
        tool_calls=[
            {"name": "work_claim", "args": {"claim_id": "CLM-1001"}, "id": "a"},
            {"name": "work_claim", "args": {"claim_id": "CLM-1002"}, "id": "b"},
        ],
    )
    llm = script(
        both, call("finish_run", summary="Both."), AIMessage(content="Finished.")
    )
    helpers = ByClaimModel(
        scripts={"CLM-1001": decide("CLM-1001"), "CLM-1002": decide("CLM-1002")}
    )
    queue_agent.run_queue(backend, make_claims(helpers), llm=llm)
    assert helpers.most_active == 1
    assert status(backend, "CLM-1001") == status(backend, "CLM-1002") == "decided"


def test_the_queue_agent_sees_only_one_line_for_each_claim(backend, make_claims):
    llm = script(
        call("work_claim", claim_id="CLM-1001"),
        call("work_claim", claim_id="CLM-1002"),
        call("finish_run", summary="Both."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(
        scripts={"CLM-1001": decide("CLM-1001"), "CLM-1002": decide("CLM-1002")}
    )
    queue_agent.run_queue(backend, make_claims(helpers), llm=llm)
    seen = llm.seen[-1]
    assert [m.type for m in seen] == [
        "system",
        "human",
        "ai",
        "tool",
        "ai",
        "tool",
        "ai",
        "tool",
    ]
    assert [m.content for m in seen if m.type == "tool"][:2] == [
        "CLM-1001: decline",
        "CLM-1002: decline",
    ]
    assert "record_decision" not in "".join(str(m.content) for m in seen)


def test_a_run_that_stops_without_finishing_keeps_the_last_reply(
    backend, db, make_claims
):
    llm = script(AIMessage(content="I worked what I could."))
    assert (
        queue_agent.run_queue(backend, make_claims(), llm=llm)
        == "I worked what I could."
    )
    run = runs.current_run(db)
    assert run is not None
    assert run.summary == "I worked what I could."
    assert run.finished is True


def test_the_system_prompt_is_the_queue_instructions(backend, make_claims):
    llm = script(AIMessage(content="Nothing to say."))
    queue_agent.run_queue(backend, make_claims(), llm=llm)
    first = llm.seen[0][0]
    assert first.type == "system"
    assert first.content == backend.queue_instructions()
    assert "up to 2 claims" in llm.seen[0][1].content


def test_nothing_waiting_means_no_run(backend, db, capsys, make_claims):
    leave_decided("CLM-1001", "CLM-1002")
    assert queue_agent.run_queue(backend, make_claims(), llm=script()) == ""
    assert capsys.readouterr().out == "No claims are waiting.\n"
    assert runs.current_run(db) is None


def stop_claim(make_claims, claim_id):
    """Work a claim until the process is stopped partway."""
    llm = script(call("get_claim", claim_id=claim_id), Killed())
    with pytest.raises(Killed):
        make_claims(llm).work_claim(claim_id)


def test_a_run_carries_on_a_stopped_claim_before_it_starts_new_ones(
    backend, db, make_claims, capsys
):
    stop_claim(make_claims, "CLM-1001")
    thread = backend.claim("CLM-1001").thread_id
    llm = script(
        call("work_claim", claim_id="CLM-1002"),
        call("finish_run", summary="Both decided."),
        AIMessage(content="Finished."),
    )
    helpers = ByClaimModel(
        scripts={
            "CLM-1001": [AIMessage(content="Not covered."), decision_call(**DECLINE)],
            "CLM-1002": decide("CLM-1002"),
        }
    )
    queue_agent.run_queue(backend, make_claims(helpers), llm=llm)
    assert capsys.readouterr().out.splitlines()[:2] == [
        "CLM-1001: decline",
        "CLM-1002: decline",
    ]
    assert backend.claim("CLM-1001").thread_id == thread
    assert claims.claim_row(db, "CLM-1001")["attempts"] == 0
    run = runs.current_run(db)
    assert run is not None
    assert run.claim_limit == 1
    assert run.started == ["CLM-1002"]


def test_a_stopped_run_is_finished_by_the_next_run(backend, db, make_claims):
    first = script(
        todos(("CLM-1001", "in_progress"), ("CLM-1002", "todo")),
        call("work_claim", claim_id="CLM-1001"),
        Killed(),
    )
    helpers = ByClaimModel(scripts={"CLM-1001": decide("CLM-1001")})
    with pytest.raises(Killed):
        queue_agent.run_queue(backend, make_claims(helpers), limit=1, llm=first)
    stopped = runs.current_run(db)
    assert stopped is not None
    assert stopped.finished is False
    assert stopped.started == ["CLM-1001"]

    second = script(
        call("work_claim", claim_id="CLM-1002"),
        call("finish_run", summary="Carried on."),
        AIMessage(content="Finished."),
    )
    queue_agent.run_queue(backend, make_claims(), limit=5, llm=second)
    prompt = second.seen[0][1].content
    assert "Carry on a run that stopped" in prompt
    assert "up to 1 claims in all" in prompt
    assert "Already started: CLM-1001." in prompt
    assert "- CLM-1002: todo" in prompt
    assert "cap of 1 claims is used up" in tool_texts(second)[0]
    run = runs.current_run(db)
    assert run is not None
    assert run.run_id == stopped.run_id
    assert (run.finished, run.summary) == (True, "Carried on.")
    assert status(backend, "CLM-1002") == "waiting"


def test_a_finished_run_is_not_carried_on(backend, db, make_claims):
    llm = script(call("finish_run", summary="Nothing."), AIMessage(content="Done."))
    queue_agent.run_queue(backend, make_claims(), limit=1, llm=llm)
    queue_agent.run_queue(
        backend, make_claims(), limit=2, llm=script(AIMessage(content="Ok."))
    )
    run = runs.current_run(db)
    assert run is not None
    assert (run.run_id, run.claim_limit) == (2, 2)


def test_command_line(monkeypatch, capsys):
    ran = []
    monkeypatch.setattr(
        "agent.__main__.run_queue", lambda _, claims, limit: ran.append(limit)
    )
    monkeypatch.setattr(ClaimAgent, "pick_up", lambda _, claim_id: f"{claim_id}: done")
    cli([])
    cli(["--limit", "3"])
    cli(["CLM-1001"])
    assert ran == [None, 3]
    assert capsys.readouterr().out == "CLM-1001: done\n"
    with pytest.raises(SystemExit):
        cli(["CLM-1001", "--limit", "3"])
