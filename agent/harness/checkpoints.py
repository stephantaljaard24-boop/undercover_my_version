"""Saving graphs' progress in Postgres, so it survives a restart."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection, sql
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool

Checkpoints = Callable[[], AbstractContextManager[BaseCheckpointSaver]]

POOL_SIZE = 4
POOL_WAIT = 60


class PostgresCheckpoints:
    """Savers on one schema, sharing a process's few connections.

    Each piece of work gets a saver of its own, because a saver lets one read or
    write through at a time. Work that finds every connection busy waits for one.
    """

    def __init__(self, url: str, schema: str):
        self.schema = schema
        # The pooler drops idle connections, so each is checked as it is lent.
        self.pool: ConnectionPool[Connection[DictRow]] = ConnectionPool(
            url,
            connection_class=Connection[DictRow],
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": dict_row,
                "options": f"-c search_path={schema}",
            },
            min_size=0,
            max_size=POOL_SIZE,
            timeout=POOL_WAIT,
            check=ConnectionPool[Connection[DictRow]].check_connection,
            open=False,
        )

    def setup(self) -> None:
        """Make the schema and the saver's tables if they are missing.

        Do this before the work starts, not from many pieces of work at once.
        """
        self.pool.open()
        with self.pool.connection() as connection:
            make_schema = sql.SQL("CREATE SCHEMA IF NOT EXISTS {}")
            connection.execute(make_schema.format(sql.Identifier(self.schema)))
            PostgresSaver(connection).setup()

    @contextmanager
    def __call__(self) -> Iterator[PostgresSaver]:
        """A saver for one piece of work."""
        self.pool.open()
        yield PostgresSaver(self.pool)

    def close(self) -> None:
        self.pool.close()
