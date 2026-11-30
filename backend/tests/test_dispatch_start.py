import httpx
import pytest
from sqlalchemy import func, select

from backend import agent_service, db, schema
from backend.agent_service import start_dispatch
from backend.tests.stand_in_auth import signed_in

REFUSAL = "A dispatch or an evaluation is already running."


def start(client, **body):
    return client.post("/api/dispatches", json=body, headers=signed_in())


def runs_stored() -> int:
    with db.engine().connect() as conn:
        return conn.execute(select(func.count()).select_from(schema.runs)).scalar_one()


@pytest.fixture
def service(monkeypatch):
    """The real call to the agent's service, with the service played by the test."""
    asked: list[tuple[str, object]] = []
    answers: list[httpx.Response] = []

    def post(url, json=None, **_kwargs):
        asked.append((url, json))
        answer = answers.pop(0) if answers else httpx.Response(202, json=json)
        answer.request = httpx.Request("POST", url)
        return answer

    monkeypatch.setattr(agent_service, "start_dispatch", start_dispatch)
    monkeypatch.setattr(httpx, "post", post)
    return asked, answers


def test_a_start_passes_n_to_the_agent_and_writes_no_row(client, service):
    asked, _ = service
    response = start(client, agents=7)
    assert response.status_code == 202
    assert response.json() == {"agents": 7}
    assert asked == [("http://127.0.0.1:8002/api/dispatches", {"agents": 7})]
    assert runs_stored() == 0


def test_the_services_refusal_is_passed_on(client, service):
    _, answers = service
    answers.append(httpx.Response(409, json={"detail": REFUSAL}))
    response = start(client, agents=3)
    assert response.status_code == 409
    assert response.json() == {"detail": REFUSAL}
    assert runs_stored() == 0


def test_a_service_that_is_not_running_gives_503(client, service, monkeypatch):
    def unreachable(*_args, **_kwargs):
        raise httpx.ConnectError("nothing is listening")

    monkeypatch.setattr(httpx, "post", unreachable)
    response = start(client, agents=3)
    assert response.status_code == 503
    assert response.json() == {"detail": "The agent's service isn't running."}


def test_any_other_answer_from_the_service_is_an_error(client, service):
    _, answers = service
    answers.append(httpx.Response(500))
    with pytest.raises(httpx.HTTPStatusError):
        start(client, agents=3)


@pytest.mark.parametrize("body", [{}, {"agents": 0}, {"agents": 26}])
def test_a_start_needs_one_to_25_claim_agents(client, started, body):
    assert start(client, **body).status_code == 422
    assert started == []
