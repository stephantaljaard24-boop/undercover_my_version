"""The claim agent's tools for UnderCover's context layer. Each answers with the
context layer's text and leaves what was looked up, and the files it came from, as the
artifact the step is made of."""

import json
from typing import Any

from langchain_core.tools import BaseTool

from agent.harness.tools import artifact_tool
from agent.undercover.tool_route import ToolRoute, gateway_name


def context_tools(route: ToolRoute) -> list[BaseTool]:
    """Build the tools of the context layer, on a route."""

    def ask(operation: str, looked_up: str, **arguments: Any) -> tuple[str, dict]:
        text = route.call(gateway_name(operation), arguments)
        sources = json.loads(text).get("sources", [])
        return text, {"looked_up": looked_up, "sources": sources}

    @artifact_tool
    def lookup_term(term: str) -> tuple[str, dict]:
        """Look up a term the policy wording defines, such as "deductible"."""
        return ask("lookup_term", f"the term {term}", term=term)

    @artifact_tool
    def describe_fields(record: str) -> tuple[str, dict]:
        """Describe the fields of a record: claim, policy or previous_claim."""
        return ask("describe_fields", f"the fields of a {record}", record=record)

    @artifact_tool
    def get_plan(plan: str) -> tuple[str, dict]:
        """Get a plan's limits, waiting periods, deductible and add-ons: economy,
        premium or first."""
        return ask("get_plan", f"the {plan} plan", plan=plan)

    @artifact_tool
    def get_claim_rules() -> tuple[str, dict]:
        """Get the rules claims operations applies to every claim."""
        return ask("get_claim_rules", "the claim rules")

    @artifact_tool
    def search_reference_data(query: str) -> tuple[str, dict]:
        """Search outside facts such as storms, strikes and product prices."""
        return ask("search_reference_data", f"outside facts about {query}", query=query)

    @artifact_tool
    def search_documents(query: str) -> tuple[str, dict]:
        """Search the policy wording and the claims manual for some words."""
        return ask("search_documents", f"the documents for {query}", query=query)

    @artifact_tool
    def read_section(document: str, number: int) -> tuple[str, dict]:
        """Read one section of policy_wording or claims_manual by its number."""
        looked_up = f"section {number} of the {document}"
        return ask("read_section", looked_up, document=document, number=number)

    return [
        lookup_term,
        describe_fields,
        get_plan,
        get_claim_rules,
        search_reference_data,
        search_documents,
        read_section,
    ]
