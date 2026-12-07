"""The tools of the claim helper, made for one claim. Each asks a route for a single
thing and fills in what the agent already knows, so the model names no id. The
context layer's tools take nothing of the claim, so they are made apart."""

from langchain_core.tools import BaseTool

from agent.harness.tools import text_tool
from agent.undercover.context_tools import context_tools
from agent.undercover.customer_memory import CustomerMemory, search_memory_tool
from agent.undercover.records import Benefit, Claim, PayoutLine
from agent.undercover.tool_route import ToolRoute, gateway_name


def claim_tools(
    route: ToolRoute, claim: Claim, memory: CustomerMemory | None = None
) -> list[BaseTool]:
    """Build the claim helper's tools for a claim, on a route. The search of the
    customer's memory is one of them only when there is a memory."""

    def ask(operation: str, **arguments: object) -> str:
        return route.call(gateway_name(operation), arguments)

    @text_tool
    def get_claim() -> str:
        """Get the claim in full: the story, the items claimed and the documents."""
        return ask("get_claim", claim_id=claim.claim_id)

    @text_tool
    def get_policy() -> str:
        """Get the claim's policy: the plan, add-ons, trip dates, cost and travelers."""
        return ask("get_policy", policy_id=claim.policy_id)

    @text_tool
    def get_customer() -> str:
        """Get the claim's customer and their earlier claims."""
        return ask("get_customer", customer_id=claim.customer_id)

    @text_tool
    def calculate_payout(
        benefit: Benefit, lines: list[PayoutLine], paid_by_others: str
    ) -> str:
        """Work out the payout on an approved claim with UnderCover's payout rules.
        Give the benefit the claim is paid under, one line for each covered item or
        expense (leave out any excluded ones), and anything a carrier, hotel or other
        party has paid or refunded for the same loss as a dollar amount such as
        "100.00", or "0.00". It returns the calculation, the payout and whether the
        payout needs a handler's sign-off."""
        return ask(
            "calculate_payout",
            claim_id=claim.claim_id,
            benefit=benefit,
            lines=[line.model_dump() for line in lines],
            paid_by_others=paid_by_others,
        )

    searching = (
        [search_memory_tool(memory, claim.customer_id, claim.claim_id)]
        if memory
        else []
    )
    return [
        get_claim,
        get_policy,
        get_customer,
        calculate_payout,
        *context_tools(route),
        *searching,
    ]
