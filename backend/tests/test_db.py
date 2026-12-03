import asyncio
from typing import cast

import httpx
import psycopg
import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import QueuePool

from backend import db
from backend.main import app
from backend.tests.stand_in_auth import signed_in


def test_without_a_database_url_the_engine_is_sqlite_on_the_given_file(
    client, tmp_path
):
    engine = db.engine()
    assert engine.url.drivername == "sqlite"
    assert engine.url.database == str(tmp_path / "test.db")


def test_an_empty_database_url_counts_as_unset(client, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "")
    assert db.engine().url.drivername == "sqlite"


def test_a_database_url_makes_a_postgres_engine_on_the_psycopg_driver(monkeypatch):
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql://user.ref:secret@host:5432/postgres"
    )
    engine = db.engine()
    assert engine.url.drivername == "postgresql+psycopg"
    assert engine.url.host == "host"
    assert "secret" not in db.describe()


def test_the_postgres_engine_uses_the_undercover_schema(monkeypatch):
    seen = {}

    def refuse(*_args, **kwargs):
        seen.update(kwargs)
        raise ConnectionError("no network in the tests")

    monkeypatch.setattr(psycopg, "connect", refuse)
    engine = db.make_engine(
        db.postgres_url("postgresql://user:secret@host:5432/postgres")
    )
    with pytest.raises(ConnectionError):
        engine.connect()
    assert seen["options"] == "-c search_path=undercover"


def test_the_postgres_pool_holds_four_connections_and_a_request_waits_for_one():
    engine = db.make_engine(
        db.postgres_url("postgresql://user:secret@host:5432/postgres")
    )
    pool = cast(QueuePool, engine.pool)
    # Exactly four are kept, so none is closed and reopened under load.
    assert (pool.size(), pool._max_overflow) == (4, 0)  # noqa: SLF001
    assert pool.timeout() == 60


def test_a_crowd_of_requests_is_served_by_four_connections(client, monkeypatch):
    # Four connections and no more, as on Postgres, and far more requests at once
    # than there are threads to run the routes.
    crowded = create_engine(
        db.engine().url,
        poolclass=QueuePool,
        pool_size=db.POOL_SIZE,
        max_overflow=0,
        pool_timeout=5,
    )
    monkeypatch.setattr(db, "engine", lambda: crowded)

    async def ask_at_once(count):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as many:
            asks = (
                many.get("/api/claims/CLM-1001", headers=signed_in())
                for _ in range(count)
            )
            return await asyncio.gather(*asks)

    answers = asyncio.run(ask_at_once(120))
    assert [answer.status_code for answer in answers] == [200] * 120


def test_a_request_waits_for_a_locked_sqlite_file(client):
    with db.engine().connect() as conn:
        assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 30_000


def test_tables_exist_after_a_seed_and_not_before(tmp_path, monkeypatch):
    monkeypatch.setenv("UNDERCOVER_DB", str(tmp_path / "empty.db"))
    assert db.tables_exist() is False
    db.reset_schema()
    assert db.tables_exist() is True
