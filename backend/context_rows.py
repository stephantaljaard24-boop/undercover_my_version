"""What seeding takes from the context layer: the payout rules and the documents.
Only seeding reads context/, so the app's own package needs neither it nor PyYAML."""

from typing import Any

from backend.payout_models import PayoutRules, PlanLimits
from context import documents, files


def payout_rules() -> PayoutRules:
    """The plans and add-ons of plans.yaml as the payout rules."""
    content, _ = files.PLANS
    add_ons = {add_on["add_on"]: add_on for add_on in content["add_ons"]}
    return PayoutRules(
        plans=[PlanLimits(**plan) for plan in content["plans"]],
        deductible_applies_to=content["deductible_applies_to"],
        electronics_per_item_limit=add_ons["electronics_plus"][
            "electronics_per_item_limit"
        ],
    )


def document_rows() -> list[dict[str, Any]]:
    """Each document's name, version, text and numbered contents."""
    return [
        {
            "name": name,
            "version": version,
            "text": text,
            "contents": documents.contents(name),
        }
        for name, (text, version, _) in files.DOCUMENTS.items()
    ]
