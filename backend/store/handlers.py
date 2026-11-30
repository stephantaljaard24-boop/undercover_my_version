"""The queries for the handlers."""

from sqlalchemy import Connection, select

from backend.models import Handler
from backend.schema import handlers
from backend.store.statements import one


def by_email(conn: Connection, email: str) -> Handler | None:
    """The handler with an email, however it is capitalized."""
    row = one(conn, select(handlers).where(handlers.c.email == email.lower()))
    return Handler(**row) if row else None
