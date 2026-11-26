import pytest
from fastapi.testclient import TestClient

from backend import agent_service
from backend.main import app
from backend.seed import seed


@pytest.fixture(autouse=True)
def sqlite_only(monkeypatch):
    """No test reaches Supabase, whatever the shell has."""
    monkeypatch.delenv("DATABASE_URL", raising=False)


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
