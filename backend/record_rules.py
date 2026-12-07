"""What a decision record needs under claims manual section 14, beyond what the
request itself checks."""

from fastapi import HTTPException

from backend.models import SECTION_14, Calculation, Decision


def require_calculation(decision: Decision, calculation: Calculation | None) -> None:
    """Raise a 422 for an approval with no calculation on file for this attempt, or
    one whose payout is not the calculation's."""
    if decision.decision != "approve":
        return
    if calculation is None:
        raise HTTPException(
            422,
            f"{SECTION_14} the calculation of the payout on this attempt: work the"
            " payout out with the payout rules first",
        )
    if calculation.payout != decision.payout:
        raise HTTPException(
            422,
            f"{SECTION_14} a payout that is the calculation's: the calculation gives"
            f" ${calculation.payout:,.2f}, not ${decision.payout:,.2f}",
        )
