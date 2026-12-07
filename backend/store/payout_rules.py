"""The payout rules that seeding loaded."""

from sqlalchemy import Connection, select

from backend.payout_models import PayoutRules
from backend.schema import payout_rules


def current(conn: Connection) -> PayoutRules:
    """The one row of rules."""
    data = conn.execute(select(payout_rules.c.data)).scalar_one()
    return PayoutRules.model_validate_json(data)
