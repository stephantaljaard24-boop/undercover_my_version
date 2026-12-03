import threading
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient

from agent import service
from agent.dispatcher import Dispatcher
from agent.harness.locks import OneStretch
from agent.tests.stubs import (
    START,
    Killed,
    SameForEveryClaim,
    approval,
    call,
    leave_only,
    script,
    sign_off,
    unreachable_backend,
)
from agent.undercover.backend import Backend
from agent.undercover.claim_agent import ClaimAgent
from backend.store import claims, runs

RUNNING = "A dispatch is already running."
STARTING = "The agent's service is still starting. Try again."


class Idle:
    """A dispatcher that finishes at once."""

    def dispatch(self, agents):
        pass


class NothingToSetUp:
    def setup(self):
        pass


@pytest.fixture(autouse=True)
def idle_service(monkeypatch):
    """A service with no work going, whatever another test left."""
    monkeypatch.setattr(service, "stretch", OneStretch())
    monkeypatch.setattr(service, "stopped_rounds", set())
    service.ready.set()


@pytest.fixture
def agent_with(monkeypatch, backend, checkpoints):
    """Give the service a claim agent on a model, and no database to set up."""

    def use(llm):
        agent = ClaimAgent(backend, checkpoints, llm)
        monkeypatch.setattr(service, "open_claims", lambda: nullcontext(agent))
        monkeypatch.setattr(service, "claim_checkpoints", NothingToSetUp)

    return use


@pytest.fixture
def service_client(agent_with) -> TestClient:
    """The agent's service over the test backend, and a model nobody calls."""
    agent_with(script())
    return TestClient(service.app)


def hold(make_claims, claim_id="CLM-1003"):
    """Work a claim that is over the limit, so it waits for a handler."""
    make_claims(script(*approval(claim_id, payout="1500.00"))).work_claim(claim_id)


def resume(service_client, claim_id="CLM-1003"):
    path = service.app.url_path_for("resume_claim", claim_id=claim_id)
    return service_client.post(path)


def start(service_client, agents=3):
    path = service.app.url_path_for("start_dispatch")
    return service_client.post(path, json={"agents": agents})


def latest(db):
    db.rollback()
    run = runs.latest_run(db, "dispatch")
    assert run is not None
    return run


def test_a_signed_off_claim_is_paid_once(service_client, backend, make_claims):
    hold(make_claims)
    sign_off("CLM-1003")
    response = resume(service_client)
    assert response.status_code == 202
    assert response.json() == {"claim_id": "CLM-1003"}
    claim = backend.claim("CLM-1003")
    assert claim.status == "decided"
    assert claim.payment is not None
    assert claim.payment.amount == "1500.00"
    assert resume(service_client).status_code == 202
    assert backend.claim("CLM-1003") == claim


def test_a_claim_still_waiting_for_a_sign_off_is_left_alone(
    service_client, backend, make_claims
):
    hold(make_claims)
    assert resume(service_client).status_code == 202
    claim = backend.claim("CLM-1003")
    assert claim.status == "awaiting_sign_off"
    assert claim.payment is None


def test_a_claim_the_command_line_is_working_is_left_alone(
    service_client, backend, db, make_claims
):
    with pytest.raises(Killed):
        make_claims(
            script(call("get_claim", claim_id="CLM-1001"), Killed())
        ).work_claim("CLM-1001")
    assert resume(service_client, "CLM-1001").status_code == 202
    assert backend.claim("CLM-1001").status == "in_progress"
    assert claims.claim_row(db, "CLM-1001")["attempts"] == 0


def test_a_start_creates_a_dispatch_with_n_that_works_the_queue(
    backend, db, agent_with
):
    leave_only("CLM-1001")
    agent_with(script(*approval()))
    response = start(TestClient(service.app), agents=5)
    assert response.status_code == 202
    assert response.json() == {"agents": 5}
    run = latest(db)
    assert (run.agents, run.status) == (5, "finished")
    assert backend.claim("CLM-1001").status == "decided"
    assert not service.stretch.taken()


def test_a_second_start_is_refused_while_one_runs(monkeypatch):
    going, release = threading.Event(), threading.Event()

    class Slow:
        def dispatch(self, agents):
            going.set()
            release.wait(timeout=10)

    monkeypatch.setattr(service, "open_dispatcher", lambda: nullcontext(Slow()))
    first = threading.Thread(target=start, args=(TestClient(service.app),))
    first.start()
    assert going.wait(timeout=10)
    refused = start(TestClient(service.app))
    assert (refused.status_code, refused.json()) == (409, {"detail": RUNNING})
    release.set()
    first.join(timeout=10)
    assert start(TestClient(service.app)).status_code == 202


def test_a_broken_dispatch_is_marked_stopped_and_frees_the_service(
    monkeypatch, db, agent_with
):
    class Broken(Dispatcher):
        def queue_to_work(self):
            raise RuntimeError("the backend is down")

    monkeypatch.setattr(service, "Dispatcher", Broken)
    agent_with(script())
    with pytest.raises(RuntimeError, match="the backend is down"):
        start(TestClient(service.app))
    assert latest(db).status == "stopped"
    assert not service.stretch.taken()


@pytest.mark.parametrize("agents", [0, 26])
def test_a_dispatch_needs_one_to_25_claim_agents(service_client, agents):
    assert start(service_client, agents).status_code == 422
    assert not service.stretch.taken()


def test_starting_up_marks_old_runs_stopped_and_refuses_starts_until_then(
    monkeypatch, backend, db
):
    up = threading.Event()

    class Starting(Backend):
        def is_up(self):
            return up.is_set() and super().is_up()

    class Rounds:
        stopped = False

        def stop_unfinished(self):
            Rounds.stopped = True

    run_id = backend.create_dispatch(START)
    slow = Starting(backend.client)
    monkeypatch.setattr(Backend, "connect", lambda: nullcontext(slow))
    monkeypatch.setattr(service, "open_rounds", lambda: nullcontext(Rounds()))
    monkeypatch.setattr(service, "BACKEND_WAIT", 0.01)
    monkeypatch.setattr(service, "open_dispatcher", lambda: nullcontext(Idle()))
    with TestClient(service.app) as started:
        refused = start(started)
        assert (refused.status_code, refused.json()) == (409, {"detail": STARTING})
        assert latest(db).status == "running"
        up.set()
        assert service.ready.wait(timeout=10)
        stopped = latest(db)
        assert (stopped.run_id, stopped.status) == (run_id, "stopped")
        assert Rounds.stopped
        assert start(started).status_code == 202


def test_the_service_will_not_start_without_the_key(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_API_KEY")
    with (
        pytest.raises(RuntimeError, match="UNDERCOVER_API_KEY is missing"),
        TestClient(service.app),
    ):
        pass


def start_evaluation(service_client, **settings):
    path = service.app.url_path_for("start_evaluation")
    body = {"set_name": "held_out", "tiny": True, "agents": 5, **settings}
    return service_client.post(path, json=body)


def test_a_start_creates_an_evaluation_that_works_its_copies(db, agent_with):
    agent_with(SameForEveryClaim(payout="20.00"))
    response = start_evaluation(TestClient(service.app), agents=4)
    assert response.status_code == 202
    assert response.json() == {"set_name": "held_out", "tiny": True, "agents": 4}
    db.rollback()
    run = runs.evaluations(db)[0]
    assert (run.set_name, run.tiny, run.agents) == ("held_out", True, 4)
    assert run.status == "finished"
    assert not service.stretch.taken()


def test_an_evaluation_is_refused_while_a_dispatch_runs(monkeypatch):
    going, release = threading.Event(), threading.Event()

    class Slow:
        def dispatch(self, agents):
            going.set()
            release.wait(timeout=10)

    monkeypatch.setattr(service, "open_dispatcher", lambda: nullcontext(Slow()))
    first = threading.Thread(target=start, args=(TestClient(service.app),))
    first.start()
    assert going.wait(timeout=10)
    refused = start_evaluation(TestClient(service.app))
    assert (refused.status_code, refused.json()) == (409, {"detail": RUNNING})
    release.set()
    first.join(timeout=10)


@pytest.mark.parametrize("settings", [{"set_name": "security"}, {"agents": 26}])
def test_an_evaluation_needs_a_known_set_and_25_agents_at_most(
    service_client, settings
):
    assert start_evaluation(service_client, **settings).status_code == 422
    assert not service.stretch.taken()


def test_the_service_knows_whether_the_backend_is_up(backend):
    assert backend.is_up()
    assert not unreachable_backend().is_up()


def test_the_services_dispatcher_sets_up_the_checkpoints_first(
    monkeypatch, backend, checkpoints
):
    done: list[str] = []

    class Tables:
        def __call__(self):
            return checkpoints()

        def setup(self):
            done.append("setup")

    monkeypatch.setattr(service, "claim_checkpoints", Tables)
    monkeypatch.setattr(Backend, "connect", lambda: nullcontext(backend))
    with service.open_dispatcher() as dispatcher:
        assert dispatcher.backend is backend
        assert dispatcher.locks is service.claim_locks
    assert done == ["setup"]


def test_the_service_has_a_health_check_and_follows_the_api_rules(service_client):
    assert service_client.get("/api/health").json() == {"status": "ok"}
    paths = service.app.openapi()["paths"]
    assert len(paths) == 8
    for path, methods in paths.items():
        for method, operation in methods.items():
            assert operation.get("operationId"), (method, path)
            assert operation.get("summary"), (method, path)
            for parameter in operation.get("parameters", []):
                assert parameter["required"], (method, path)
