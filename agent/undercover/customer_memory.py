"""The agent's own notes on each customer, in AgentCore Memory: what is saved after a
claim, what is searched for while one is worked, and whether memory is on at all."""

import logging
import os
from collections.abc import Callable
from typing import Any

import boto3
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, ToolException
from langgraph.store.base import BaseStore
from langgraph_checkpoint_aws import AgentCoreMemoryStore

from agent.harness.tools import artifact_tool
from agent.undercover.backend import Backend
from agent.undercover.claim_state import ClaimState
from agent.undercover.records import ClaimFacts

MEMORY_VARIABLE = "UNDERCOVER_MEMORY_ID"
# Where the memory keeps what it makes of the notes: everything about one customer is
# under their own path, and each claim's summary is under it too.
CUSTOMERS = "customers"
SEARCH_LIMIT = 5

logger = logging.getLogger(__name__)


class CustomerMemory:
    """Saves and searches the notes on customers in a store."""

    def __init__(self, store: BaseStore):
        self.store = store

    def save(
        self, customer_id: str, facts: ClaimFacts, decision: dict[str, Any]
    ) -> str:
        """Save two events, the claim as the customer's and the decision as the
        agent's, with the claim as their session. Say what was saved."""
        items = "; ".join(f"{i.description} ${i.amount}" for i in facts.items)
        claim = (
            f"Claim {facts.claim_id}: {facts.summary} Benefit claimed: "
            f"{facts.claim_type}. It happened on {facts.incident_date} in "
            f"{facts.incident_location}. Items claimed: {items}."
        )
        verdict = (
            f"Decision on claim {facts.claim_id}: {decision['decision']}, payout "
            f"${decision['payout']}, under {decision['policy_section']}. "
            f"{decision['explanation']}"
        )
        namespace = (customer_id, facts.claim_id)
        self.store.put(namespace, "claim", {"message": HumanMessage(claim)})
        self.store.put(namespace, "decision", {"message": AIMessage(verdict)})
        return f"{claim}\n{verdict}"

    def search(self, customer_id: str, claim_id: str, query: str) -> list[str]:
        """What is remembered of one customer, apart from the claim being worked."""
        found = self.store.search(
            (CUSTOMERS, customer_id), query=query, limit=SEARCH_LIMIT
        )
        own = f"/{CUSTOMERS}/{customer_id}/claims/{claim_id}"
        return [
            item.value["content"]
            for item in found
            if not any(n.startswith(own) for n in item.value.get("namespaces", []))
        ]


def choose_memory() -> CustomerMemory | None:
    """The memory in AgentCore when its id is set, else none. Read when a claim graph
    is built, with the credentials and region the AWS CLI uses."""
    memory_id = os.getenv(MEMORY_VARIABLE)
    if not memory_id:
        return None
    region = boto3.Session().region_name
    return CustomerMemory(AgentCoreMemoryStore(memory_id=memory_id, region_name=region))


def search_memory_tool(
    memory: CustomerMemory, customer_id: str, claim_id: str
) -> BaseTool:
    """The tool that searches one customer's memory, made for their claim: it takes a
    query and no customer, so no other customer's notes can come back."""

    @artifact_tool
    def search_memory(query: str) -> tuple[str, dict]:
        """Search what UnderCover remembers of this claim's customer from their
        earlier claims."""
        try:
            found = memory.search(customer_id, claim_id, query)
        except Exception as error:
            raise ToolException(f"Memory could not be searched: {error}") from error
        text = "\n".join(f"- {note}" for note in found)
        return text or "Nothing is remembered of this customer.", {
            "searched": query,
            "found": found,
        }

    return search_memory


def remembering(
    backend: Backend, memory: CustomerMemory, customer_id: str
) -> Callable[..., dict[str, Any]]:
    """The node that saves what a claim and its decision say, once it is recorded.

    A claim the check referred is not saved, and a store that can't be reached
    leaves the decision as it is, with a warning.
    """

    def remember(state: ClaimState) -> dict[str, Any]:
        if state["flagged"]:
            return {}
        claim_id = state["claim_id"]
        facts = backend.claim_facts(claim_id)
        try:
            saved = memory.save(customer_id, facts, dict(state))
        except Exception as error:
            logger.warning("Could not save the memory of %s: %s", claim_id, error)
            return {}
        backend.add_step(claim_id, "memory_save", f"Saved to the memory:\n{saved}")
        return {}

    return remember
