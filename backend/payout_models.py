"""The payout rules as the app keeps them: the plans, what the deductible applies to
and the electronics add-on's limit. Seeding loads them from the context layer."""

from decimal import Decimal

from pydantic import BaseModel


class PlanLimits(BaseModel):
    """One plan's limits, waiting periods and deductible."""

    plan: str
    trip_cancellation_max: Decimal
    trip_delay_waiting_hours: int
    trip_delay_max: Decimal
    baggage_delay_waiting_hours: int
    baggage_delay_max: Decimal
    baggage_max: Decimal
    per_item_limit: Decimal
    passport_max: Decimal
    emergency_medical_max: Decimal
    deductible: Decimal


class PayoutRules(BaseModel):
    plans: list[PlanLimits]
    deductible_applies_to: list[str]
    electronics_per_item_limit: Decimal
