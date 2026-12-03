"""The database: Supabase when DATABASE_URL is set, else SQLite."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import cache
from pathlib import Path
from typing import Any

from anyio import CapacityLimiter, to_thread
from anyio.lowlevel import RunVar
from sqlalchemy import Connection, Engine, create_engine, inspect, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.pool import NullPool

from backend.schema import metadata

DEFAULT_DB = Path(__file__).parent / "undercover.db"
SCHEMA = "undercover"
POOL_SIZE = 4
# How long a request waits for a connection, or for a locked SQLite file.
POOL_WAIT = 60
SQLITE_WAIT = 30


def db_path() -> Path:
    """Return the SQLite file, from UNDERCOVER_DB if it is set."""
    return Path(os.getenv("UNDERCOVER_DB") or DEFAULT_DB)


def postgres_url(url: str) -> URL:
    """Turn a Postgres connection string into one for the psycopg driver."""
    return make_url(url).set(drivername="postgresql+psycopg")


def postgres_settings() -> dict[str, Any]:
    """The engine's settings for Postgres.

    It has at most 4 connections, kept open, and a request that finds them all busy
    waits for one. On AWS Lambda each request opens a connection of its own and
    sends no prepared statements, which Supabase's transaction pooler needs.
    """
    options = f"-c search_path={SCHEMA}"
    if os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        connect = {"options": options, "prepare_threshold": None}
        return {"poolclass": NullPool, "connect_args": connect}
    return {
        "connect_args": {"options": options},
        "pool_size": POOL_SIZE,
        "max_overflow": 0,
        "pool_timeout": POOL_WAIT,
        "pool_pre_ping": True,
    }


@cache
def make_engine(url: URL) -> Engine:
    """Build the engine for a URL, once."""
    if url.drivername == "sqlite":
        wait = {"timeout": SQLITE_WAIT}
        return create_engine(url, poolclass=NullPool, connect_args=wait)
    return create_engine(url, **postgres_settings())


def engine() -> Engine:
    """Return the engine for Supabase if DATABASE_URL is set, else for SQLite."""
    if url := os.getenv("DATABASE_URL"):
        return make_engine(postgres_url(url))
    return make_engine(URL.create("sqlite", database=str(db_path())))


# The threads that open connections, for each event loop.
opening_threads: RunVar[CapacityLimiter] = RunVar("opening_threads")


def opening() -> CapacityLimiter:
    try:
        return opening_threads.get()
    except LookupError:
        limiter = CapacityLimiter(POOL_SIZE)
        opening_threads.set(limiter)
        return limiter


@asynccontextmanager
async def borrowed() -> AsyncIterator[Connection]:
    """Lend a connection for part of a request.

    Requests wait for a connection apart from the threads that run the routes. If
    they waited on those, a crowd would take every one, and the requests holding a
    connection could never run to give it back.
    """
    conn = await to_thread.run_sync(engine().connect, limiter=opening())
    try:
        yield conn
    finally:
        await to_thread.run_sync(conn.close)


async def connection() -> AsyncIterator[Connection]:
    """Open a connection for the length of one request."""
    async with borrowed() as conn:
        yield conn


def describe() -> str:
    """Say which database the engine is on, without the password."""
    return engine().url.render_as_string(hide_password=True)


def tables_exist() -> bool:
    """True when the database already has the claims table."""
    return inspect(engine()).has_table("claims")


def reset_schema() -> None:
    """Empty the database and create the tables again.

    On Postgres that drops the whole undercover schema, the agent's saved progress
    included. The agent creates its own tables again the next time it runs.
    """
    if engine().dialect.name == "postgresql":
        with engine().begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
            conn.execute(text(f"CREATE SCHEMA {SCHEMA}"))
    else:
        metadata.drop_all(engine())
    metadata.create_all(engine())
