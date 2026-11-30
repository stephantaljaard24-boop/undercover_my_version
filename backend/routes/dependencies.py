"""What a route asks FastAPI for."""

from typing import Annotated

from anyio import to_thread
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Connection

from backend import rules, sign_in
from backend.db import borrowed, connection
from backend.models import Handler
from backend.store import handlers

# Given back as soon as the route has answered, before anything that runs after.
Db = Annotated[Connection, Depends(connection, scope="function")]

bearer = HTTPBearer(
    auto_error=False, description="A handler's access token from Supabase Auth"
)
Token = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def signed_in_email(token: Token) -> str:
    if token is None:
        raise HTTPException(401, "Sign in to do this.")
    return sign_in.email_of(token.credentials)


async def signed_in(email: Annotated[str, Depends(signed_in_email)]) -> Handler:
    """The handler a request is signed in as.

    It gives its connection back at once, so a route may go on to wait for another
    service. A route that takes a connection too lists the handler first, so that
    no request ever holds two.
    """
    async with borrowed() as conn:
        found = await to_thread.run_sync(handlers.by_email, conn, email)
    return rules.require_handler(found, email)


SignedIn = Annotated[Handler, Depends(signed_in)]
