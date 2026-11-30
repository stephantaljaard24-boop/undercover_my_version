"""The service's side of a round: one stretch of work at a time, a refusal that
records nothing, and its own pieces over the real backend."""

import threading
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from agent import round_work, service
from agent.dispatcher import RoundEvaluation
from agent.harness.locks import OneStretch
from agent.round_work import RoundWork
from agent.tests.rounds import (
    Improver,
    already_scored,
    proposes_change,
    says,
    stop,
    view,
    working,
)
from agent.undercover.backend import Backend
from agent.undercover.improver_backend import ImproverBackend


@pytest.fixture(autouse=True)
def idle_service(monkeypatch):
    monkeypatch.setattr(service, "stretch", OneStretch())
    monkeypatch.setattr(service, "stopped_rounds", set())
    service.ready.set()


@pytest.fixture
def work(client, saver) -> RoundWork:
    """Round work on the test backend with a scripted improver."""
    already_scored(client)
    llm = Improver(messages=iter([proposes_change(), says(), says()]))
    return working(client, saver, llm)


@pytest.fixture
def agent(work, monkeypatch) -> TestClient:
    """The service, working rounds on that."""
    monkeypatch.setattr(service, "open_rounds", lambda: nullcontext(work))
    return TestClient(service.app)


def its(operation: str, **ids: object) -> str:
    """The service's own path for an operation."""
    return str(service.app.url_path_for(operation, **ids))


def start(agent):
    return agent.post(its("start_round"), json={"handler": "Dana Whitfield"})


def approve(agent, round_id, number=1):
    path = its("approve_proposal", round_id=round_id, number=number)
    return agent.post(path, json={"handler": "Dana Whitfield"})


def dispatch(agent):
    return agent.post(its("start_dispatch"), json={"agents": 1})


@pytest.fixture
def slow_dispatch(monkeypatch):
    """A dispatch that runs until the test lets it end."""
    going, release = threading.Event(), threading.Event()

    class Slow:
        def dispatch(self, agents):
            going.set()
            release.wait(timeout=30)

    monkeypatch.setattr(service, "open_dispatcher", lambda: nullcontext(Slow()))
    other = TestClient(service.app)
    thread = threading.Thread(target=dispatch, args=(other,))

    def run() -> None:
        thread.start()
        assert going.wait(timeout=10)

    yield run
    release.set()
    thread.join(timeout=10)


def test_a_start_works_the_round_to_its_first_pause(client, agent):
    response = start(agent)
    assert response.status_code == 202
    round_id = response.json()["round_id"]
    assert view(client, round_id)["stage"] == "change_waiting"
    assert not service.stretch.taken()


def test_a_dispatch_and_an_evaluation_run_while_a_round_waits(
    client, agent, monkeypatch
):
    worked: list[str] = []

    class Noting:
        def dispatch(self, agents):
            worked.append("dispatch")

        def evaluate(self, set_name, tiny, agents):
            worked.append("evaluation")

    monkeypatch.setattr(service, "open_dispatcher", lambda: nullcontext(Noting()))
    round_id = start(agent).json()["round_id"]
    assert view(client, round_id)["stage"] == "change_waiting"
    settings = {"set_name": "held_out", "tiny": True, "agents": 5}
    assert dispatch(agent).status_code == 202
    started = agent.post(its("start_evaluation"), json=settings)
    assert started.status_code == 202
    assert worked == ["dispatch", "evaluation"]


def test_an_approval_while_a_dispatch_runs_is_refused_and_records_nothing(
    client, agent, slow_dispatch
):
    round_id = start(agent).json()["round_id"]
    before = view(client, round_id)
    slow_dispatch()
    for response in (approve(agent, round_id), start(agent)):
        assert response.status_code == 409
        assert response.json() == {"detail": "A dispatch is already running."}
    assert view(client, round_id) == before


def test_a_rejection_passes_its_reason_to_the_round(client, agent):
    round_id = start(agent).json()["round_id"]
    path = its("reject_proposal", round_id=round_id, number=1)
    body = {"handler": "Dana Whitfield", "reason": "Not yet."}
    assert agent.post(path, json=body).status_code == 202
    found = view(client, round_id)
    assert found["proposals"][0]["rejection"] == "Not yet."
    assert not service.stretch.taken()


def test_the_backends_refusal_is_passed_on_and_frees_the_service(client, agent):
    round_id = start(agent).json()["round_id"]
    second = start(agent)
    assert second.status_code == 409
    assert second.json()["detail"] == f"Round {round_id} is already open."
    unknown = approve(agent, round_id, 7)
    assert unknown.status_code == 404
    assert not service.stretch.taken()
    assert view(client, round_id)["stage"] == "change_waiting"


def test_a_start_that_fails_frees_the_service(monkeypatch):
    def broken():
        raise RuntimeError("the backend is down")

    monkeypatch.setattr(service, "open_rounds", broken)
    with pytest.raises(RuntimeError, match="the backend is down"):
        start(TestClient(service.app))
    assert not service.stretch.taken()


def test_a_round_names_itself_while_it_works(work, agent, monkeypatch):
    refusals = []

    def begin(_round_id: str) -> None:
        refusals.append(dispatch(TestClient(service.app)).json())

    monkeypatch.setattr(work, "begin", begin)
    start(agent)
    assert refusals == [{"detail": "The improver is already running."}]


def test_a_stopped_round_takes_no_decision_and_leaves_the_service_free(client, agent):
    round_id = start(agent).json()["round_id"]
    stop(client, round_id)
    refused = approve(agent, round_id)
    assert refused.status_code == 409
    assert not service.stretch.taken()


def test_a_stop_reaches_the_rounds_claim_agents(agent):
    stopped = agent.post(its("stop_round", round_id="round-1a2b3c4d"))
    assert stopped.status_code == 202
    assert "round-1a2b3c4d" in service.stopped_rounds


class Tables:
    """Checkpoints that note they were set up, and lend the test's saver."""

    def __init__(self, saver):
        self.saver = saver
        self.set_up = 0

    def setup(self):
        self.set_up += 1

    def __call__(self):
        return nullcontext(self.saver)


def test_the_services_own_pieces_work_on_the_real_clients(
    monkeypatch, client, backend, saver
):
    tables = Tables(saver)
    monkeypatch.setattr(service, "claim_checkpoints", lambda: tables)
    rounds = ImproverBackend(backend.client)
    monkeypatch.setattr(ImproverBackend, "connect", lambda: nullcontext(rounds))
    with service.open_rounds() as work:
        assert work.rounds is rounds
        assert work.stopped("round-none") is False
        with work.checkpoints() as lent:
            assert lent is saver
    assert tables.set_up == 1
    worked: list[object] = []

    class Noting:
        def evaluate_in_round(self, test):
            worked.append(test)

    monkeypatch.setattr(service, "open_dispatcher", lambda: nullcontext(Noting()))
    current = backend.configuration(None)
    test = RoundEvaluation("round-1", current, "held_out", 5, lambda: False)
    service.evaluate_in_round(test)
    assert worked == [test]
    assert round_work.round_work


def test_starting_up_stops_the_rounds_a_restart_cut_off(monkeypatch, client, backend):
    rounds = ImproverBackend(backend.client)
    round_id = rounds.create_round("Dana Whitfield").round_id
    monkeypatch.setattr(Backend, "connect", lambda: nullcontext(backend))
    monkeypatch.setattr(ImproverBackend, "connect", lambda: nullcontext(rounds))
    service.stretch.take("The service's start")
    service.stop_old_work()
    assert view(client, round_id)["stage"] == "stopped"
    assert not service.stretch.taken()
