"""The claim agent's tools for the context layer, on both routes, against the real
context layer on the direct route and a stand-in Gateway on the other."""

import asyncio
import json

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from agent.tests.routes import asked, tools_on
from agent.tests.stubs import COVERED, call, decision_call, script
from agent.undercover import mcp_calls
from agent.undercover.direct_route import DirectRoute
from agent.undercover.gateway_route import GatewayRoute
from agent.undercover.route_choice import GATEWAY_VARIABLE, choose_route
from agent.undercover.tool_route import GatewayRefused
from backend.store import claims

CONTEXT_TOOLS = {
    "lookup_term",
    "describe_fields",
    "get_plan",
    "get_claim_rules",
    "search_reference_data",
    "search_documents",
    "read_section",
}


async def listed(url: str) -> set[str]:
    client = httpx.AsyncClient()
    async with client, streamable_http_client(url, http_client=client) as streams:
        session = ClientSession(streams[0], streams[1])
        async with session:
            await session.initialize()
            return {tool.name for tool in (await session.list_tools()).tools}


def test_the_real_server_lists_its_tools_and_answers_the_agents_call(context_url):
    assert asyncio.run(listed(context_url)) == CONTEXT_TOOLS
    answer = mcp_calls.call_tool(context_url, "get_plan", {"plan": "first"})
    assert json.loads(answer)["plan"] == "first"


def route_for(through_the_gateway, backend, gateway_server, context_url, monkeypatch):
    """The route a claim graph would choose, set up for one of the two."""
    if not through_the_gateway:
        monkeypatch.delenv(GATEWAY_VARIABLE)
    return choose_route(backend)


def test_the_claim_agent_has_the_seven_context_tools_and_no_id_to_give(
    backend, context_layer
):
    tools = tools_on(DirectRoute(backend, context_layer), backend)
    assert set(tools) >= CONTEXT_TOOLS
    assert tools["read_section"].args["number"]["type"] == "integer"
    assert set(tools["get_plan"].args) == {"plan"}
    assert tools["get_claim_rules"].args == {}


@pytest.mark.parametrize("through_the_gateway", [False, True])
def test_a_context_tool_answers_with_its_file_and_source_as_the_artifact(
    backend, gateway, context_layer, monkeypatch, through_the_gateway
):
    route = route_for(through_the_gateway, backend, gateway, context_layer, monkeypatch)
    tools = tools_on(route, backend)
    message = asked(tools["get_plan"], plan="premium")
    assert message.status == "success"
    assert json.loads(message.text)["details"]["deductible"] == "50.00"
    assert message.artifact == {
        "looked_up": "the premium plan",
        "sources": [
            {
                "file": "plans.yaml",
                "system": "Policy administration",
                "owner": "Product",
                "reviewed": "2026-09-01",
            }
        ],
    }
    expected = "undercover-context___get_plan" if through_the_gateway else None
    assert (gateway.calls[-1][0] if expected else None) == expected


@pytest.mark.parametrize("through_the_gateway", [False, True])
def test_each_context_tool_is_answered_on_each_route(
    backend, gateway, context_layer, monkeypatch, through_the_gateway
):
    route = route_for(through_the_gateway, backend, gateway, context_layer, monkeypatch)
    tools = tools_on(route, backend)
    asks = {
        "lookup_term": {"term": "Deductible"},
        "describe_fields": {"record": "claim"},
        "get_plan": {"plan": "economy"},
        "get_claim_rules": {},
        "search_reference_data": {"query": "lisbon strike"},
        "search_documents": {"query": "repeat claims"},
        "read_section": {"document": "claims_manual", "number": 14},
    }
    assert set(asks) == CONTEXT_TOOLS
    for name, arguments in asks.items():
        message = asked(tools[name], **arguments)
        assert message.status == "success", (name, message.text)
        assert json.loads(message.text)["sources"], name
    if through_the_gateway:
        assert {name for name, *_ in gateway.calls} == {
            f"undercover-context___{name}" for name in asks
        }


@pytest.mark.parametrize("through_the_gateway", [False, True])
def test_a_refusal_by_the_context_layer_reaches_the_model_as_a_refusal(
    backend, gateway, context_layer, monkeypatch, through_the_gateway
):
    route = route_for(through_the_gateway, backend, gateway, context_layer, monkeypatch)
    tools = tools_on(route, backend)
    message = asked(tools["read_section"], document="claims_manual", number=99)
    assert message.status == "error"
    assert "Section 99 of claims_manual not found" in message.text
    assert not message.text.startswith(GatewayRefused.OPENING)
    assert message.artifact is None
    unknown = asked(tools["get_plan"], plan="gold")
    assert (unknown.status, "economy, premium, first" in unknown.text) == (
        "error",
        True,
    )


def test_the_gateways_refusal_of_a_context_tool_is_the_gateways(backend, gateway):
    gateway.denied = {"undercover-context___search_documents"}
    tools = tools_on(choose_route(backend), backend)
    message = asked(tools["search_documents"], query="strike")
    assert message.status == "error"
    assert message.text.startswith(GatewayRefused.OPENING)


def test_the_route_names_the_context_tools_as_the_gateway_does(backend, context_layer):
    assert GatewayRoute("http://x", None).name_of("lookup_term") == (  # type: ignore[arg-type]
        "undercover-context___lookup_term"
    )
    assert DirectRoute(backend, context_layer).name_of("lookup_term") == "lookup_term"


def test_each_lookup_is_a_step_with_its_file_and_source(
    backend, db, make_claims, context_layer
):
    llm = script(
        call("lookup_term", term="Deductible"),
        call("read_section", document="claims_manual", number=9),
        call("search_documents", query="zzzzqqqq"),
        COVERED,
        decision_call(),
    )
    make_claims(llm).work_claim("CLM-1001")
    steps = claims.steps(db, "CLM-1001")
    lookups = [(s.text, s.source) for s in steps if s.kind == "lookup"]
    assert [text for text, _ in lookups] == [
        "the term Deductible",
        "section 9 of the claims_manual",
        "the documents for zzzzqqqq",
    ]
    glossary, manual, nothing = (source for _, source in lookups)
    assert glossary is not None
    assert glossary.file == "glossary.yaml"
    assert manual is not None
    assert manual.owner == "Head of claims operations"
    assert nothing is None
    assert "tool_result" not in [s.kind for s in steps if "term" in s.text]
    named = [s.text for s in steps if s.kind == "tool_call"]
    assert named[0].startswith("lookup_term ")
