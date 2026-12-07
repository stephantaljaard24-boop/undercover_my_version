"""The dispatcher, over the real claim agent, a stub model and an in-memory saver."""

import threading
import time
from contextlib import nullcontext

import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_core.messages import AIMessage
from sqlalchemy import func, select

from agent import service
from agent.dispatcher import Dispatcher
from agent.harness import tracing
from agent.harness.handoff import Handled, Run
from agent.harness.locks import Locks
from agent.tests.stubs import (
    COVERED,
    QUEUE,
    ByClaimModel,
    approval,
    backend_over,
    call,
    decision_call,
    leave_only,
    priced,
    script,
    sign_off,
)
from agent.undercover.backend import Backend
from agent.undercover.claim_agent import ClaimAgent
from backend import schema
from backend.store import claims, runs


def decline():
    """A model's script on one claim: a reply, then a decline."""
    refusal = decision_call(decision="decline", payout="0.00")
    return [AIMessage(content="Not covered."), refusal]


def dispatcher(backend, work, locks=None) -> Dispatcher:
    return Dispatcher(backend, work, locks or Locks(), report=lambda _: None)


def recording(seen: list[str]):
    """Work that only notes the claims it was handed."""

    def work(claim_id: str, _run: Run) -> Handled:
        seen.append(claim_id)
        return Handled(f"{claim_id}: done")

    return work


def test_an_evaluation_is_told_it_is_one_and_a_dispatch_is_not(backend):
    seen: list[bool] = []

    def work(claim_id: str, run: Run) -> Handled:
        seen.append(run.evaluation)
        return Handled(f"{claim_id}: done")

    dispatcher(backend, work).evaluate("evaluation", True, 1)
    assert seen
    assert all(seen)
    seen.clear()
    dispatcher(backend, work).dispatch(1)
    assert seen
    assert not any(seen)


def count(db, table) -> int:
    return db.execute(select(func.count()).select_from(table)).scalar_one()


def latest(db):
    run = runs.latest_run(db, "dispatch")
    assert run is not None
    return run


def claim_ids_of(db):
    return [c.claim_id for c in runs.run_claims_of(db, latest(db).run_id)]


def test_a_dispatch_works_what_is_in_progress_and_waiting_oldest_first(backend, db):
    leave_only("CLM-1001", "CLM-1002", "CLM-1003", "CLM-1008")
    backend.start_claim("CLM-1002")
    claims.set_status(db, "CLM-1004", "awaiting_sign_off")
    claims.set_status(db, "CLM-1005", "needs_handler")
    seen: list[str] = []
    lines = dispatcher(backend, recording(seen)).dispatch(1)
    oldest_first = ["CLM-1001", "CLM-1008", "CLM-1003", "CLM-1002"]
    assert seen == oldest_first
    assert sorted(lines) == sorted(f"{claim_id}: done" for claim_id in oldest_first)
    assert claim_ids_of(db) == oldest_first


def test_a_dispatch_records_its_run_and_finishes_it(backend, db, monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    leave_only("CLM-1001")
    dispatcher(backend, recording([])).dispatch(7)
    run = latest(db)
    assert (run.status, run.agents) == ("finished", 7)
    assert (run.model, run.effort) == ("openai/gpt-6-luna", "low")
    assert run.finished_at is not None
    summary = runs.summary_of(db, run.run_id)
    assert summary is not None
    assert summary.waiting == ["CLM-1001"]


def test_a_dispatch_with_nothing_to_work_finishes(backend, db):
    leave_only()
    assert dispatcher(backend, recording([])).dispatch(3) == []
    assert latest(db).status == "finished"


@pytest.mark.parametrize("agents", [1, 3, 25])
def test_n_claims_are_worked_at_once_and_never_more(backend, agents):
    guard = threading.Lock()
    active: list[str] = []
    most = 0

    def work(claim_id: str, _run: Run) -> Handled:
        nonlocal most
        with guard:
            active.append(claim_id)
            most = max(most, len(active))
        time.sleep(0.2)
        with guard:
            active.remove(claim_id)
        return Handled(claim_id)

    lines = dispatcher(backend, work).dispatch(agents)
    assert sorted(lines) == QUEUE
    assert most == agents


@pytest.mark.parametrize(
    "busy", [ModelRateLimitError("slow down"), ModelTimeoutError("too slow")]
)
def test_a_busy_model_that_clears_is_the_same_attempt(backend, db, make_claims, busy):
    leave_only("CLM-1001")
    # The graph's three quick tries all find the model busy, then it clears.
    replies = [call("get_claim"), busy, busy, busy]
    llm = ByClaimModel(scripts={"CLM-1001": [*replies, COVERED, decision_call()]})
    agent = make_claims(llm)
    threads = []

    def work(claim_id: str, run: Run) -> Handled:
        try:
            return agent.pick_up(claim_id, run)
        finally:
            threads.append(backend.claim(claim_id).thread_id)

    lines = dispatcher(backend, work).dispatch(1)
    assert lines == ["CLM-1001: approve $420.00, paid"]
    assert len(threads) == 2
    assert threads[0] == threads[1]
    assert claims.claim_row(db, "CLM-1001")["attempts"] == 0
    assert count(db, schema.decisions) == count(db, schema.payments) == 1


def test_a_claim_that_stays_busy_waits_for_the_next_dispatch(backend, db, make_claims):
    leave_only("CLM-1001", "CLM-1002")
    # Four tries of the dispatcher, each with the graph's three.
    busy = [ModelRateLimitError("slow down")] * 12
    llm = ByClaimModel(scripts={"CLM-1001": busy, "CLM-1002": decline()})
    lines = dispatcher(backend, make_claims(llm).pick_up).dispatch(2)
    assert sorted(lines) == [
        "CLM-1001: not finished (ModelRateLimitError: slow down), left for a dispatch",
        "CLM-1002: decline",
    ]
    assert llm.scripts["CLM-1001"] == []
    left = backend.claim("CLM-1001")
    assert left.status == "in_progress"
    assert latest(db).status == "finished"
    summary = runs.summary_of(db, latest(db).run_id)
    assert summary is not None
    assert (summary.in_progress, summary.declined) == (["CLM-1001"], 1)

    later = ByClaimModel(scripts={"CLM-1001": [COVERED, decision_call()]})
    lines = dispatcher(backend, make_claims(later).pick_up).dispatch(2)
    assert lines == ["CLM-1001: approve $420.00, paid"]
    assert backend.claim("CLM-1001").thread_id == left.thread_id
    assert claims.claim_row(db, "CLM-1001")["attempts"] == 0


def test_a_failed_claim_is_tried_once_more_and_then_left_for_a_handler(
    backend, db, make_claims
):
    leave_only("CLM-1001", "CLM-1002")
    broken = [RuntimeError("boom")] * 3
    llm = ByClaimModel(scripts={"CLM-1001": [*broken, *decline()]})
    lines = dispatcher(backend, make_claims(llm).pick_up).dispatch(2)
    assert sorted(lines) == [
        "CLM-1001: decline",
        "CLM-1002: failed again (RuntimeError: model is down), left for a handler",
    ]
    assert claims.claim_row(db, "CLM-1001")["attempts"] == 1
    assert backend.claim("CLM-1002").status == "needs_handler"
    summary = runs.summary_of(db, latest(db).run_id)
    assert summary is not None
    assert summary.needs_handler == ["CLM-1002"]


def test_a_backend_error_on_one_claim_does_not_stop_the_dispatch(
    client, db, checkpoints
):
    class Broken(Backend):
        def claim(self, claim_id):
            if claim_id == "CLM-1001":
                raise RuntimeError("the backend is down")
            return super().claim(claim_id)

    leave_only("CLM-1001", "CLM-1002")
    broken = backend_over(client, Broken)
    llm = ByClaimModel(scripts={"CLM-1002": decline()})
    agent = ClaimAgent(broken, checkpoints, llm)
    lines = dispatcher(broken, agent.pick_up).dispatch(2)
    assert sorted(lines) == [
        "CLM-1001: not finished (RuntimeError: the backend is down), "
        "left for a dispatch",
        "CLM-1002: decline",
    ]
    assert latest(db).status == "finished"


def test_a_dispatch_that_breaks_is_marked_stopped(client, db):
    class Broken(Backend):
        def set_run_claims(self, run_id, claim_ids):
            raise RuntimeError("the backend is down")

    broken = backend_over(client, Broken)
    with pytest.raises(RuntimeError, match="the backend is down"):
        dispatcher(broken, recording([])).dispatch(3)
    run = latest(db)
    assert (run.status, run.finished_at) == ("stopped", None)


def test_a_claim_being_resumed_is_left_out(backend):
    leave_only("CLM-1001", "CLM-1002")
    locks = Locks()
    seen: list[str] = []
    with locks.of("CLM-1001"):
        dispatcher(backend, recording(seen), locks).dispatch(2)
    assert seen == ["CLM-1002"]


def test_a_sign_off_during_a_claims_work_waits_its_turn(
    client, db, checkpoints, monkeypatch
):
    resumed = threading.Thread(target=service.carry_on, args=("CLM-1003",))
    waited: list[bool] = []

    class SignsOffDuringTheWork(Backend):
        def record_decision(self, claim_id, decision):
            claim = super().record_decision(claim_id, decision)
            sign_off(claim_id)
            resumed.start()
            resumed.join(timeout=0.3)
            waited.append(resumed.is_alive())
            return claim

    leave_only("CLM-1003")
    quick = backend_over(client, SignsOffDuringTheWork)
    llm = script(*approval(payout="1500.00"))
    agent = ClaimAgent(quick, checkpoints, llm)
    monkeypatch.setattr(service, "open_claims", lambda: nullcontext(agent))
    lines = dispatcher(quick, agent.pick_up, service.claim_locks).dispatch(1)
    resumed.join(timeout=10)
    assert waited == [True]
    assert not resumed.is_alive()
    assert lines == ["CLM-1003: approve $1500.00, paid"]
    assert count(db, schema.payments) == 1


class Starts(BaseCallbackHandler):
    """Notes each graph that starts: the run it is part of, and its metadata."""

    def __init__(self):
        self.graphs: list[tuple[object, dict]] = []

    def on_chain_start(
        self, serialized, inputs, *, run_id, parent_run_id=None, **kwargs
    ):
        if kwargs.get("name") == "LangGraph":
            self.graphs.append((parent_run_id, kwargs.get("metadata") or {}))


def test_a_dispatched_claim_stands_alone_and_is_tagged_with_its_run(
    backend, db, make_claims, monkeypatch
):
    starts = Starts()
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "secret")
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "public")
    monkeypatch.setattr(tracing, "CallbackHandler", lambda: starts)
    monkeypatch.setattr(tracing, "flush", lambda: None)
    leave_only("CLM-1003")
    llm = script(*approval(payout="1500.00"))
    dispatcher(backend, make_claims(llm).pick_up).dispatch(1)
    claim = backend.claim("CLM-1003")
    [(parent, metadata)] = starts.graphs
    assert parent is None
    assert metadata["langfuse_session_id"] == claim.thread_id
    assert metadata["langfuse_tags"] == ["CLM-1003", latest(db).run_id]

    sign_off("CLM-1003")
    resumed = make_claims(script()).carry_on("CLM-1003", paused_only=True)
    assert resumed.line == "CLM-1003: approve $1500.00, paid"
    assert starts.graphs[-1][1]["langfuse_tags"] == ["CLM-1003"]


def test_cost_and_time_are_recorded_under_the_run_failed_tries_included(
    backend, db, make_claims
):
    leave_only("CLM-1001")
    broken = [RuntimeError("boom")] * 3
    replies = [
        priced(call("get_claim"), 0.0004),
        *broken,
        priced(COVERED, 0.0001),
        priced(decision_call(), 0.0002),
    ]
    llm = ByClaimModel(scripts={"CLM-1001": replies})
    dispatcher(backend, make_claims(llm).pick_up).dispatch(1)
    run_id = latest(db).run_id
    for table in (schema.model_calls, schema.work_times):
        assert set(db.execute(select(table.c.run_id)).scalars()) == {run_id}
    # The claim starts again after its failure, so the check reads it twice, and
    # the claim agent's model answered three times.
    assert count(db, schema.model_calls) == 5
    assert count(db, schema.work_times) == 2
    [line] = runs.run_claims_of(db, run_id)
    assert str(line.cost) == "0.0007"
