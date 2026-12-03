import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event

from backend import agent_key, agent_service, judge, sign_in
from backend.main import app
from backend.seed import seed
from backend.tests import stand_in_auth, stand_in_judge
from backend.tests.agents_key import AGENT_KEY, AGENTS_HEADERS


@event.listens_for(Engine, "connect")
def skip_the_disk_sync(connection, _record) -> None:
    """A test's database is thrown away, so SQLite need not wait for the disk."""
    if type(connection).__module__.startswith("sqlite3"):
        connection.execute("PRAGMA synchronous = OFF")


@pytest.fixture(autouse=True)
def sqlite_only(monkeypatch):
    """No test reaches Supabase, whatever the shell has, nor uses a free model."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MODEL_NAME", raising=False)


@pytest.fixture(autouse=True)
def agents_key(monkeypatch) -> str:
    """The key the backend and the agent's requests share, whatever the shell has."""
    monkeypatch.setenv(agent_key.VARIABLE, AGENT_KEY)
    return AGENT_KEY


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


@pytest.fixture(autouse=True)
def rounds_asked(monkeypatch) -> list[tuple]:
    """What the backend asked the agent's service to do about rounds."""
    asked: list[tuple] = []

    def start(handler: str) -> str:
        asked.append(("start", handler))
        return "round-1a2b3c4d"

    monkeypatch.setattr(agent_service, "start_round", start)
    for name in ("approve", "reject", "stop_round"):
        monkeypatch.setattr(agent_service, name, lambda *a: asked.append(a))
    return asked


@pytest.fixture
def anonymous(tmp_path, monkeypatch):
    """A client with no credentials, on a freshly seeded database."""
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "test.db"))
    seed()
    return TestClient(app)


@pytest.fixture
def key_only(anonymous):
    """The same database, for a client with the agent's key and no sign-in."""
    return TestClient(app, headers=AGENTS_HEADERS)


@pytest.fixture
def client(anonymous):
    """The same database, for a client with the agent's key and Dana Whitfield's
    sign-in, so it may call whatever the agent or a handler may."""
    return TestClient(app, headers={**AGENTS_HEADERS, **stand_in_auth.signed_in()})
