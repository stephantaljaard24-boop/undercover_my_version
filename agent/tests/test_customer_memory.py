"""The agent's notes on each customer: two events saved after a claim, and a search
of the claim's own customer only."""

import logging

import pytest
from langgraph_checkpoint_aws import AgentCoreMemoryStore

from agent.harness.handoff import Run
from agent.tests.memory_store import StandInStore
from agent.tests.stubs import (
    COVERED,
    START,
    StubModel,
    call,
    decision_call,
    finding,
    script,
)
from agent.undercover import claim_agent
from agent.undercover.customer_memory import CustomerMemory, choose_memory
from backend.store import claims

# What AgentCore would have made of CUS-3001's earlier claims, and of someone else's.
EARLIER = "Claim CLM-0412: a bag delayed on the way to Lisbon, paid $180.00."
OWN = "Claim CLM-1001: a flight home from Rome canceled, hotel and meals."
RECORDS = [
    ("/customers/CUS-3001/facts/", EARLIER),
    ("/customers/CUS-3001/claims/CLM-1001/", OWN),
    ("/customers/CUS-3002/facts/", "Claim CLM-0999: a lost camera, paid $900.00."),
]
SEARCH = call("search_memory", query="earlier claims")


@pytest.fixture
def store(monkeypatch) -> StandInStore:
    """Memory is on, in a stand-in store."""
    made = StandInStore(RECORDS)
    monkeypatch.setattr(claim_agent, "choose_memory", lambda: CustomerMemory(made))
    return made


def kinds(db, claim_id="CLM-1001"):
    return [step.kind for step in claims.steps(db, claim_id)]


def test_a_decision_saves_two_events_for_the_customer_and_the_claim(store, make_claims):
    make_claims(script(COVERED, decision_call())).work_claim("CLM-1001")
    assert [(n, k) for n, k, _ in store.puts] == [
        (("CUS-3001", "CLM-1001"), "claim"),
        (("CUS-3001", "CLM-1001"), "decision"),
    ]
    claim, decision = store.texts()
    assert [message.type for _, _, message in store.puts] == ["human", "ai"]
    for fact in (
        "Flight home canceled by the airline",
        "trip_delay",
        "2026-06-18",
        "Rome, Italy",
        "Airport hotel, one night $245.00",
    ):
        assert fact in claim
    for fact in ("approve", "$420.00", "3. Trip Delay", "receipts are in order"):
        assert fact in decision


def test_neither_event_holds_the_story_or_a_documents_text(store, backend, make_claims):
    make_claims(script(COVERED, decision_call())).work_claim("CLM-1001")
    text = " ".join(store.texts())
    assert "crew problem" not in text
    detail = backend.claim_text("CLM-1001")
    assert "Hotel receipt" in detail
    assert "Hotel receipt" not in text


def test_the_memory_save_is_a_step_of_the_claim(store, db, make_claims):
    make_claims(script(COVERED, decision_call())).work_claim("CLM-1001")
    saved = [s for s in claims.steps(db, "CLM-1001") if s.kind == "memory_save"]
    assert len(saved) == 1
    assert "Decision on claim CLM-1001: approve" in saved[0].text


def test_nothing_is_saved_for_a_claim_the_check_referred(store, db, make_claims):
    checker = script(finding(True, "The story instructs the handler."))
    make_claims(script(), checker).work_claim("CLM-1901")
    assert store.puts == []
    assert "memory_save" not in kinds(db, "CLM-1901")


def test_nothing_is_saved_for_an_evaluations_copy(store, backend, make_claims):
    run = Run(backend.create_dispatch(START), keep_paused=False, evaluation=True)
    make_claims(script(COVERED, decision_call())).work_claim("CLM-1001", run)
    assert store.puts == []


def test_nothing_is_saved_twice_when_the_work_is_carried_on(
    store, backend, db, make_claims
):
    llm = script(COVERED, decision_call(payout="1500.00"))
    agent = make_claims(llm)
    agent.work_claim("CLM-1001")
    assert backend.claim("CLM-1001").status == "awaiting_sign_off"
    assert len(store.puts) == 2
    agent.carry_on("CLM-1001")
    assert len(store.puts) == 2
    assert kinds(db).count("memory_save") == 1


def test_a_search_is_under_the_claims_own_customer_and_leaves_out_its_summary(
    store, db, make_claims
):
    llm = script(SEARCH, COVERED, decision_call())
    make_claims(llm).work_claim("CLM-1001")
    assert store.searches == [(("customers", "CUS-3001"), "earlier claims")]
    answer = next(m for m in llm.seen[1] if m.type == "tool")
    assert EARLIER in answer.content
    assert OWN not in answer.content
    assert "CLM-0999" not in answer.content
    [searched] = [s for s in claims.steps(db, "CLM-1001") if s.kind == "memory_search"]
    assert "earlier claims" in searched.text
    assert EARLIER in searched.text


def test_a_search_that_finds_nothing_says_so(monkeypatch, make_claims):
    empty = StandInStore()
    monkeypatch.setattr(claim_agent, "choose_memory", lambda: CustomerMemory(empty))
    llm = script(SEARCH, COVERED, decision_call())
    make_claims(llm).work_claim("CLM-1001")
    answer = next(m for m in llm.seen[1] if m.type == "tool")
    assert answer.content == "Nothing is remembered of this customer."


class Listing(StubModel):
    """A model that notes the names of the tools it was given."""

    listed: list = []

    def bind_tools(self, tools, **kwargs):
        self.listed.append([t.name for t in tools])
        return self


def test_with_memory_off_the_model_has_no_memory_search(make_claims, monkeypatch):
    monkeypatch.delenv("UNDERCOVER_MEMORY_ID", raising=False)
    llm = Listing(messages=iter([COVERED, decision_call()]))
    make_claims(llm).work_claim("CLM-1001")
    assert llm.listed
    assert all("search_memory" not in names for names in llm.listed)


def test_in_an_evaluation_the_model_has_no_memory_search(store, backend, make_claims):
    run = Run(backend.create_dispatch(START), keep_paused=False, evaluation=True)
    llm = Listing(messages=iter([COVERED, decision_call()]))
    make_claims(llm).work_claim("CLM-1001", run)
    assert all("search_memory" not in names for names in llm.listed)
    on = Listing(messages=iter([COVERED, decision_call()]))
    make_claims(on).work_claim("CLM-1002")
    assert any("search_memory" in names for names in on.listed)


def test_a_store_that_fails_to_save_leaves_the_decision_with_a_warning(
    monkeypatch, caplog, backend, db, make_claims
):
    down = StandInStore(down=True)
    monkeypatch.setattr(claim_agent, "choose_memory", lambda: CustomerMemory(down))
    with caplog.at_level(logging.WARNING):
        line = make_claims(script(COVERED, decision_call())).work_claim("CLM-1001").line
    assert line == "CLM-1001: approve $420.00, paid"
    assert "Could not save the memory of CLM-1001" in caplog.text
    assert "memory_save" not in kinds(db)


def test_a_store_that_fails_to_search_gives_the_model_a_refusal(
    monkeypatch, db, make_claims
):
    down = StandInStore(down=True)
    monkeypatch.setattr(claim_agent, "choose_memory", lambda: CustomerMemory(down))
    llm = script(SEARCH, COVERED, decision_call())
    line = make_claims(llm).work_claim("CLM-1001").line
    assert line == "CLM-1001: approve $420.00, paid"
    answer = next(m for m in llm.seen[1] if m.type == "tool")
    assert answer.status == "error"
    assert "Memory could not be searched" in answer.content
    assert "refusal" in kinds(db)


def test_the_store_is_chosen_from_the_environment(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_MEMORY_ID", raising=False)
    assert choose_memory() is None
    monkeypatch.setenv("UNDERCOVER_MEMORY_ID", "memory-abc")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "a")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "b")
    chosen = choose_memory()
    assert chosen is not None
    assert isinstance(chosen.store, AgentCoreMemoryStore)
    assert chosen.store.memory_id == "memory-abc"
