from collections.abc import Callable, Iterator
from contextlib import nullcontext

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import Connection

from agent.harness import graphs
from agent.harness.checkpoints import Checkpoints
from agent.tests import context_server, stand_in_gateway
from agent.tests.routes import AWS
from agent.tests.stubs import PassesEveryClaim, backend_over
from agent.undercover import claim_agent, route_choice
from agent.undercover.backend import Backend
from agent.undercover.claim_agent import ClaimAgent
from backend.db import engine
from backend.tests.recording import put_calculation


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch):
    monkeypatch.setattr(graphs, "RETRY_DELAY", 0)
    monkeypatch.setattr(graphs, "BUSY_DELAY", 0)


@pytest.fixture
def no_calculation() -> None:
    """Ask for this to leave a test's approvals with no calculation on file."""


@pytest.fixture(autouse=True)
def a_calculation_is_on_file(request, monkeypatch):
    """An approval can't be recorded without the calculation of its payout, which
    the real agent makes with its tool. A script that approves doesn't call the
    tool, so each approval gets a calculation of its own payout written first,
    unless a test asks for `no_calculation`."""
    if "no_calculation" in request.fixturenames:
        return
    record = Backend.record_decision

    def with_calculation(self, claim_id, decision):
        if decision.decision == "approve":
            put_calculation(claim_id, decision.payout)
        return record(self, claim_id, decision)

    monkeypatch.setattr(Backend, "record_decision", with_calculation)


@pytest.fixture(autouse=True)
def the_check_passes_every_claim(monkeypatch):
    """No test asks a real model to check a claim: unless a test hands the claim
    agent a check of its own, it finds nothing."""
    monkeypatch.setattr(claim_agent, "checking_model", PassesEveryClaim)


@pytest.fixture(scope="session")
def context_url() -> Iterator[str]:
    """The real context layer on a local port, served once for the whole run."""
    with context_server.serving() as url:
        yield url


@pytest.fixture
def context_layer(context_url: str, monkeypatch: pytest.MonkeyPatch) -> str:
    """The agent set to use that context layer, as it would use its own."""
    monkeypatch.setenv(route_choice.CONTEXT_VARIABLE, context_url)
    return context_url


@pytest.fixture
def gateway(key_only, monkeypatch):
    """A stand-in Gateway in front of the app under test, which the agent is set to
    use as it would use its own."""
    for name, value in AWS.items():
        monkeypatch.setenv(name, value)
    with stand_in_gateway.serving(key_only) as server:
        monkeypatch.setenv(route_choice.GATEWAY_VARIABLE, server.url)
        yield server


@pytest.fixture
def backend(anonymous: TestClient) -> Backend:
    """The agent's way to the backend, over the in-process app and a fresh database.

    The test client sends no credentials of its own, so each request has only the
    agent's key, which the backend client adds."""
    return backend_over(anonymous)


@pytest.fixture
def db(anonymous: TestClient) -> Iterator[Connection]:
    """The same database, to check what the backend stored."""
    with engine().connect() as conn:
        yield conn


@pytest.fixture
def saver() -> BaseCheckpointSaver:
    """Where the graphs save their progress. It outlives a graph, as a database does."""
    return InMemorySaver()


@pytest.fixture
def checkpoints(saver: BaseCheckpointSaver) -> Checkpoints:
    return lambda: nullcontext(saver)


@pytest.fixture
def make_claims(
    backend: Backend, checkpoints: Checkpoints
) -> Callable[..., ClaimAgent]:
    """Build a claim agent on the model, and on a check if given one, which stands
    in for a restart."""
    return lambda llm=None, checker=None: ClaimAgent(backend, checkpoints, llm, checker)
