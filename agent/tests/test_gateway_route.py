"""The claim agent's tools on both routes: through a stand-in Gateway, and direct."""

import asyncio
import json
import threading

import httpx
import pytest
from botocore.credentials import Credentials

from agent.tests.routes import AWS, NO_CONTEXT, asked, tools_on
from agent.tests.stubs import COVERED, approval, call, decision_call, script, sign_off
from agent.undercover import mcp_calls
from agent.undercover.direct_route import DirectRoute
from agent.undercover.gateway_route import GatewayRoute
from agent.undercover.route_choice import GATEWAY_VARIABLE, choose_route
from agent.undercover.signing import SERVICE, SigV4Auth
from agent.undercover.tool_route import GatewayRefused, ToolRefused, gateway_name
from backend.store import claims

LINE = {
    "description": "Suitcase",
    "amount": "239.99",
    "quantity": 1,
    "kind": "item",
    "nights": 0,
    "hours": "0",
}
PAYOUT = {"benefit": "baggage", "lines": [LINE], "paid_by_others": "100.00"}


def test_the_model_tools_go_through_the_gateway_by_its_names(backend, gateway):
    tools = tools_on(choose_route(backend), backend)
    assert "My flight home from Rome" in tools["get_claim"].invoke({})
    assert "premium" in tools["get_policy"].invoke({})
    assert "CLM-0412" in tools["get_customer"].invoke({})
    assert '"payout": "89.99"' in tools["calculate_payout"].invoke(PAYOUT)
    calls = {name: arguments for name, arguments, _ in gateway.calls}
    assert calls["undercover-app___get_claim"] == {"claim_id": "CLM-1001"}
    assert calls["undercover-app___get_policy"] == {"policy_id": "POL-2001"}
    assert calls["undercover-app___get_customer"] == {"customer_id": "CUS-3001"}


def test_money_goes_to_the_gateway_as_numbers_and_every_call_is_signed(
    backend, gateway
):
    tools_on(choose_route(backend), backend)["calculate_payout"].invoke(PAYOUT)
    name, arguments, headers = gateway.calls[0]
    assert name == "undercover-app___calculate_payout"
    assert arguments["paid_by_others"] == 100.0
    assert arguments["lines"][0]["amount"] == 239.99
    assert arguments["lines"][0]["hours"] == 0.0
    assert headers["Authorization"].startswith(
        "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE"
    )
    assert f"/us-east-1/{SERVICE}/aws4_request" in headers["Authorization"]
    assert headers["X-Amz-Security-Token"] == "token"


def test_both_routes_give_the_model_the_same_tools_and_the_same_claim_text(
    backend, gateway
):
    direct = tools_on(DirectRoute(backend, NO_CONTEXT), backend)
    through = tools_on(choose_route(backend), backend)
    assert isinstance(choose_route(backend), GatewayRoute)
    assert {n: t.args for n, t in direct.items()} == {
        n: t.args for n, t in through.items()
    }
    assert direct["get_claim"].invoke({}) == through["get_claim"].invoke({})
    assert direct["get_policy"].invoke({}) == through["get_policy"].invoke({})


def test_no_tool_takes_an_id_from_the_model(backend):
    tools = tools_on(DirectRoute(backend, NO_CONTEXT), backend)
    names = {name for tool in tools.values() for name in tool.args}
    assert names.isdisjoint({"claim_id", "policy_id", "customer_id"})


def test_a_tool_reads_only_its_own_claims_customer(backend):
    other = tools_on(DirectRoute(backend, NO_CONTEXT), backend, "CLM-1005")
    assert "Oliver Grant" in other["get_customer"].invoke({})
    assert "Maya Patel" not in other["get_customer"].invoke({})


@pytest.mark.parametrize("through_the_gateway", [False, True])
def test_the_app_refusing_a_call_is_a_refusal_on_each_route(
    backend, gateway, monkeypatch, through_the_gateway
):
    if not through_the_gateway:
        monkeypatch.delenv(GATEWAY_VARIABLE)
    route = choose_route(backend)
    # Nothing has been decided on the claim, so the app won't pay it.
    with pytest.raises(ToolRefused) as refused:
        route.call(gateway_name("pay_claim"), {"claim_id": "CLM-1001", "amount": "10"})
    assert not isinstance(refused.value, GatewayRefused)
    assert "no approved payout" in str(refused.value)


def test_the_gateways_refusal_reaches_the_model_as_a_refusal(backend, gateway):
    gateway.denied = {"undercover-app___calculate_payout"}
    tools = tools_on(choose_route(backend), backend)
    message = asked(tools["calculate_payout"], **PAYOUT)
    assert message.status == "error"
    assert message.text.startswith(GatewayRefused.OPENING)
    assert "Tool Execution Denied" in message.text


def test_a_tool_the_gateway_refuses_is_recorded_as_its_refusal_and_the_work_goes_on(
    backend, db, gateway, make_claims
):
    gateway.denied = {"undercover-app___calculate_payout"}
    llm = script(call("calculate_payout", **PAYOUT), COVERED, decision_call())
    line = make_claims(llm).work_claim("CLM-1001").line
    assert line == "CLM-1001: approve $420.00, paid"
    steps = claims.steps(db, "CLM-1001")
    refusal = next(step for step in steps if step.kind == "refusal")
    assert refusal.refused_by == "gateway"
    assert refusal.text.startswith(GatewayRefused.OPENING)
    named = [s.text for s in steps if s.kind == "tool_call"]
    assert named[0].startswith("undercover-app___calculate_payout {")


def test_a_refusal_by_the_context_layer_is_not_labeled_as_the_gateways(
    backend, db, gateway, make_claims
):
    llm = script(
        call("read_section", document="claims_manual", number=99),
        COVERED,
        decision_call(),
    )
    make_claims(llm).work_claim("CLM-1001")
    refusal = next(s for s in claims.steps(db, "CLM-1001") if s.kind == "refusal")
    assert refusal.refused_by is None


def test_a_payment_the_gateway_refuses_waits_for_a_sign_off_which_pays_it_once(
    client, backend, db, gateway, make_claims
):
    body = {
        **client.get("/api/settings").json()["settings"],
        "approval_limit": "5000.00",
    }
    assert client.put("/api/settings", json=body).status_code == 200
    llm = script(*approval(payout="1500.00"))
    line = make_claims(llm).work_claim("CLM-1003").line
    assert line == "CLM-1003: approve $1500.00, payment waiting for sign-off"
    held = backend.claim("CLM-1003")
    assert (held.status, held.payment) == ("awaiting_sign_off", None)
    steps = claims.steps(db, "CLM-1003")
    refusal = next(step for step in steps if step.kind == "refusal")
    assert refusal.refused_by == "gateway"
    assert [name for name, *_ in gateway.calls][-1] == "undercover-app___pay_claim"

    sign_off("CLM-1003")
    paid = make_claims(script()).carry_on("CLM-1003", paused_only=True)
    assert paid.line == "CLM-1003: approve $1500.00, paid"
    assert backend.claim("CLM-1003").payment.amount == "1500.00"  # type: ignore[union-attr]


def test_a_payment_within_the_policy_is_made_through_the_gateway(
    backend, gateway, make_claims
):
    line = make_claims(script(*approval())).work_claim("CLM-1001").line
    assert line == "CLM-1001: approve $420.00, paid"
    assert [name for name, *_ in gateway.calls][-1] == "undercover-app___pay_claim"


def test_the_route_is_chosen_when_asked_and_not_when_imported(backend, monkeypatch):
    monkeypatch.delenv(GATEWAY_VARIABLE, raising=False)
    assert isinstance(choose_route(backend), DirectRoute)
    for name, value in AWS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv(GATEWAY_VARIABLE, "https://gateway.example/mcp")
    assert isinstance(choose_route(backend), GatewayRoute)


def test_a_request_is_signed_for_agentcore_with_the_credentials_it_is_given():
    auth = SigV4Auth(Credentials("AKID", "SECRET", "TOKEN"), "eu-west-1")
    request = httpx.Request("POST", "https://gateway.example/mcp", json={"a": 1})
    signed = next(auth.auth_flow(request))
    assert signed.headers["Authorization"].startswith(
        "AWS4-HMAC-SHA256 Credential=AKID/"
    )
    assert (
        "/eu-west-1/bedrock-agentcore/aws4_request" in signed.headers["Authorization"]
    )
    assert signed.headers["X-Amz-Date"]
    assert signed.headers["X-Amz-Security-Token"] == "TOKEN"


def test_a_bridged_call_leaves_the_threads_event_loop_as_it_was(gateway):
    asyncio.set_event_loop(asyncio.new_event_loop())
    before = asyncio.get_event_loop_policy().get_event_loop()
    mcp_calls.call_tool(
        gateway.url, "undercover-app___get_policy", {"policy_id": "POL-2001"}
    )
    assert asyncio.get_event_loop_policy().get_event_loop() is before


def test_a_bridged_call_works_on_a_thread_that_has_no_loop(gateway):
    results: list[str] = []

    def call_it() -> None:
        results.append(
            mcp_calls.call_tool(
                gateway.url, "undercover-app___get_policy", {"policy_id": "POL-2001"}
            )
        )

    thread = threading.Thread(target=call_it)
    thread.start()
    thread.join()
    assert json.loads(results[0])["plan"] == "premium"


def test_a_call_that_the_context_layer_refuses_raises_a_refusal(gateway):
    with pytest.raises(ToolRefused, match="99"):
        mcp_calls.call_tool(
            gateway.url,
            "undercover-context___read_section",
            {"document": "claims_manual", "number": 99},
        )
