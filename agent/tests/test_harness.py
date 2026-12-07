"""The harness on its own: no claims, no backend."""

import contextvars
from decimal import Decimal

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import ToolException
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg_pool import ConnectionPool

from agent.harness import graphs, timing
from agent.harness.checkpoints import PostgresCheckpoints
from agent.harness.handoff import Handled, Run, hand_off
from agent.harness.locks import Locks
from agent.harness.model import (
    BUSY,
    ModelChoice,
    Usage,
    chat_model,
    chosen_model,
    usage_of,
)
from agent.harness.steps import RESULT_LIMIT, Taken, steps_of
from agent.harness.tools import text_tool
from agent.tests.stubs import call
from agent.undercover.checkpoints import claim_checkpoints

DATABASE = "postgresql://user:secret@host:5432/postgres"


def test_steps_of_each_kind_of_message():
    assert steps_of(AIMessage(content="hi")) == [Taken("reply", "hi")]
    asked = call("look", thing="cat")
    assert steps_of(asked) == [Taken("tool_call", '{"thing": "cat"}', tool="look")]
    result = ToolMessage(content="x" * (RESULT_LIMIT + 5), tool_call_id="1")
    assert steps_of(result) == [Taken("tool_result", "x" * RESULT_LIMIT + "...")]
    assert steps_of(HumanMessage(content="hello")) == []


def test_a_tool_that_refused_is_a_refusal_and_its_artifact_is_kept():
    refused = ToolMessage(content="Not today.", tool_call_id="1", status="error")
    assert steps_of(refused) == [Taken("refusal", "Not today.")]
    found = ToolMessage(content="A cat.", tool_call_id="1", artifact={"file": "cats"})
    assert steps_of(found) == [Taken("tool_result", "A cat.", {"file": "cats"})]


def test_a_refusal_goes_back_to_the_model_as_text():
    @text_tool
    def refuse() -> str:
        """Always refused."""
        raise ToolException("Not today.")

    assert refuse.invoke({}) == "Not today."


LUNA = ModelChoice("openai/gpt-6-luna", "low")


def test_the_model_wanted_is_the_one_called(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert chosen_model(LUNA) == LUNA
    model = chat_model(LUNA)
    assert model.model_name == "openai/gpt-6-luna"
    assert model.reasoning_effort == "low"


def test_none_is_an_effort_that_is_sent(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    assert chat_model(ModelChoice(LUNA.name, "none")).reasoning_effort == "none"


def test_model_name_chooses_another_model_with_no_effort(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    choice = chosen_model(LUNA)
    assert choice == ModelChoice("openrouter/free", "default")
    model = chat_model(choice)
    assert model.model_name == "openrouter/free"
    assert model.reasoning_effort is None


def test_a_model_call_gives_up_after_a_minute_and_the_client_does_not_retry(
    monkeypatch,
):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    model = chat_model(LUNA)
    assert model.request_timeout == 60
    assert model.root_client.max_retries == 0
    assert chat_model(LUNA, timeout=300).request_timeout == 300


def test_the_usage_of_a_reply_is_what_openrouter_reports():
    used = {"prompt_tokens": 1200, "completion_tokens": 80, "cost": 0.00043238}
    reply = AIMessage(content="ok", response_metadata={"token_usage": used})
    assert usage_of(reply) == Usage(1200, 80, Decimal("0.00043238"))
    assert usage_of(AIMessage(content="ok")) == Usage(0, 0, Decimal(0))


def test_the_model_call_limit_stops_the_next_call():
    assert graphs.count_call(0) == 1
    assert graphs.count_call(graphs.MODEL_CALL_LIMIT - 1) == graphs.MODEL_CALL_LIMIT
    with pytest.raises(graphs.CallLimitExceeded):
        graphs.count_call(graphs.MODEL_CALL_LIMIT)


def test_a_call_limit_is_not_retried_but_other_errors_are():
    retry_on = graphs.retry_policy().retry_on
    assert callable(retry_on)
    assert retry_on(TimeoutError("timed out")) is True
    assert retry_on(graphs.CallLimitExceeded("too many")) is False


def test_a_busy_model_is_waited_out_longer_each_time(monkeypatch):
    monkeypatch.setattr(graphs, "BUSY_DELAY", 10.0)
    policy = graphs.waiting_policy(BUSY)
    assert policy.max_attempts == 4
    assert (policy.initial_interval, policy.backoff_factor) == (10.0, 2.0)
    assert policy.retry_on == BUSY


def test_each_item_has_its_own_lock():
    locks = Locks()
    with locks.of("a"):
        assert locks.held("a")
        assert not locks.held("b")
    assert not locks.held("a")


def test_work_handed_off_sees_nothing_of_the_callers_context():
    seen = contextvars.ContextVar("seen", default="nothing")
    seen.set("the caller's")

    def work(item: str, run: Run) -> Handled:
        return Handled(f"{item} in {run.run_id} sees {seen.get()}")

    handled = hand_off(work, "a", Run("run-1"))
    assert handled == Handled("a in run-1 sees nothing", again=False)


def test_work_is_timed_however_it_ends(monkeypatch):
    ticks = iter([10.0, 11.5, 20.0, 22.0])
    monkeypatch.setattr(timing, "clock", lambda: next(ticks))
    taken: list[int] = []
    with timing.timed(taken.append):
        pass
    with pytest.raises(ValueError, match="broke"), timing.timed(taken.append):
        raise ValueError("broke")
    assert taken == [1500, 2000]


def test_the_checkpoint_pool_holds_four_connections_at_most_and_waits_for_one():
    pool = PostgresCheckpoints(DATABASE, "undercover").pool
    assert (pool.min_size, pool.max_size, pool.timeout) == (0, 4, 60)
    assert pool.closed


def test_each_piece_of_work_has_a_saver_of_its_own_on_the_shared_pool(monkeypatch):
    monkeypatch.setattr(ConnectionPool, "open", lambda _: None)
    checkpoints = PostgresCheckpoints(DATABASE, "undercover")
    with checkpoints() as first, checkpoints() as second:
        assert isinstance(first, PostgresSaver)
        assert first is not second
        assert first.conn is second.conn is checkpoints.pool
    checkpoints.close()


def test_a_process_has_one_pool_on_the_database_url(monkeypatch):
    claim_checkpoints.cache_clear()
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        claim_checkpoints()
    monkeypatch.setenv("DATABASE_URL", DATABASE)
    assert claim_checkpoints() is claim_checkpoints()
    assert claim_checkpoints().schema == "undercover"
    claim_checkpoints.cache_clear()
