import pytest
from fastapi.testclient import TestClient

from backend import agent_service, judge, sign_in
from backend.main import app
from backend.seed import seed
from backend.tests import stand_in_auth, stand_in_judge


@pytest.fixture(autouse=True)
def sqlite_only(monkeypatch):
    """No test reaches Supabase, whatever the shell has, nor uses a free model."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MODEL_NAME", raising=False)


@pytest.fixture(scope="session")
def judge_server():
    with stand_in_judge.serving() as server:
        yield server


@pytest.fixture(autouse=True)
def judge_stand_in(monkeypatch, judge_server):
    """The judge is played by the stand-in, which no test's evaluation can miss."""
    judge_server.reset()
    monkeypatch.setenv("JUDGE_URL", judge_server.address)
    monkeypatch.setenv("OPENROUTER_API_KEY", "a-test-key")
    judge.address.cache_clear()
    return judge_server


@pytest.fixture(scope="session")
def auth_address():
    with stand_in_auth.serving() as address:
        yield address


@pytest.fixture(autouse=True)
def sign_in_stand_in(monkeypatch, auth_address):
    """Sign-ins are checked against the stand-in's key, whatever the shell has."""
    monkeypatch.setenv("VITE_SUPABASE_URL", auth_address)
    sign_in.keys.cache_clear()


@pytest.fixture(autouse=True)
def notified(monkeypatch) -> list[str]:
    """The claims the backend told the agent about. No test reaches a real service."""
    claims: list[str] = []
    monkeypatch.setattr(agent_service, "notify_signed_off", claims.append)
    return claims


@pytest.fixture(autouse=True)
def started(monkeypatch) -> list[int]:
    """The N of each dispatch the backend asked the agent to start."""
    agents: list[int] = []
    monkeypatch.setattr(agent_service, "start_dispatch", agents.append)
    return agents


@pytest.fixture(autouse=True)
def evaluations_started(monkeypatch) -> list[tuple[str, bool, int]]:
    """What each evaluation the backend asked the agent to start was with."""
    asked: list[tuple[str, bool, int]] = []
    monkeypatch.setattr(
        agent_service, "start_evaluation", lambda *settings: asked.append(settings)
    )
    return asked


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "test.db"))
    seed()
    return TestClient(app)
