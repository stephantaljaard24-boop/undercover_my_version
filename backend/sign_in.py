"""Checking a handler's access token against Supabase Auth's public keys."""

import os
from functools import cache

import jwt
from fastapi import HTTPException

KEYS_PATH = "/auth/v1/.well-known/jwks.json"
AUDIENCE = "authenticated"
# Supabase signs with an asymmetric key, so no secret is shared with it.
ALGORITHMS = ["ES256", "RS256"]
TIMEOUT = 10


@cache
def keys() -> jwt.PyJWKClient:
    """The project's public keys. The project's address is read once."""
    url = os.environ["VITE_SUPABASE_URL"].rstrip("/")
    return jwt.PyJWKClient(f"{url}{KEYS_PATH}", timeout=TIMEOUT)


def email_of(token: str) -> str:
    """The email a good token was signed in with. Raise a 401 for any other token."""
    try:
        claims = jwt.decode(
            token,
            keys().get_signing_key_from_jwt(token).key,
            algorithms=ALGORITHMS,
            audience=AUDIENCE,
            options={"require": ["exp", "email"]},
        )
    except jwt.PyJWKClientConnectionError:
        reason = "Your sign-in can't be checked: Supabase Auth can't be reached."
        raise HTTPException(503, reason) from None
    except jwt.PyJWTError:
        reason = "Your sign-in isn't valid. Sign in again."
        raise HTTPException(401, reason) from None
    return claims["email"]
