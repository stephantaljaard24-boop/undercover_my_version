"""How the store runs a statement."""

from fastapi import HTTPException
from sqlalchemy import Connection, Executable, RowMapping, Select


def found[Row](row: Row | None, key: object) -> Row:
    """Return the row, or raise a 404 naming the key it was looked up by."""
    if row is None:
        raise HTTPException(404, f"{key} not found")
    return row


def one(conn: Connection, query: Select) -> RowMapping | None:
    return conn.execute(query).mappings().first()


def write(conn: Connection, *statements: Executable) -> None:
    """Run the statements as one transaction."""
    for statement in statements:
        conn.execute(statement)
    conn.commit()
