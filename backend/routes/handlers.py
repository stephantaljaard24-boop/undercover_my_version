"""The handler who is signed in."""

from fastapi import APIRouter

from backend.models import Handler
from backend.routes.dependencies import SignedIn

router = APIRouter()


@router.get("/me", operation_id="get_me")
def get_me(handler: SignedIn) -> Handler:
    """Get the handler who is signed in, and what they may do."""
    return handler
