"""The policies and customers behind the claims."""

from fastapi import APIRouter

from backend.models import Customer, Policy
from backend.routes.dependencies import Db, KeyOrSignedIn
from backend.store import claims

router = APIRouter()


@router.get(
    "/policies/{policy_id}", operation_id="get_policy", dependencies=[KeyOrSignedIn]
)
def get_policy(policy_id: str, conn: Db) -> Policy:
    """Get a policy with its plan, add-ons, trip and travelers."""
    return claims.policy(conn, policy_id)


@router.get(
    "/customers/{customer_id}",
    operation_id="get_customer",
    dependencies=[KeyOrSignedIn],
)
def get_customer(customer_id: str, conn: Db) -> Customer:
    """Get a customer with their earlier claims."""
    return claims.customer(conn, customer_id)
