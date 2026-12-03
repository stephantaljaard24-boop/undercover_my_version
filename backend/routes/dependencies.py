"""What a route asks FastAPI for."""

from typing import Annotated

from anyio import to_thread
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Connection

from backend import agent_key, rules, sign_in
from backend.db import borrowed, connection
from backend.models import Handler
from backend.store import handlers

# Given back as soon as the route has answered, before anything that runs after.
Db = Annotated[Connection, Depends(connection, scope="function")]

bearer = HTTPBearer(
    auto_error=False, description="A handler's access token from Supabase Auth"
)
Token = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def sent_the_key(request: Request) -> bool:
    """True if the request carries the agent's key. It is read from the request,
    so that no route gains an input for it."""
    return agent_key.is_agents_key(request.headers.get(agent_key.HEADER))


def require_key(request: Request) -> None:
    if not sent_the_key(request):
        raise HTTPException(401, "The agent's key is missing or wrong.")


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


async def key_or_signed_in(request: Request, token: Token) -> None:
    """Let in the agent's key or a signed-in handler. The key never stands in for a
    handler: a route that needs one takes SignedIn."""
    if not sent_the_key(request):
        await signed_in(signed_in_email(token))


SignedIn = Annotated[Handler, Depends(signed_in)]
# Listed with a route's dependencies, which run before its connection is taken.
AgentKey = Depends(require_key)
KeyOrSignedIn = Depends(key_or_signed_in)
SignInRequired = Depends(signed_in)
