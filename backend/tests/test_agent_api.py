"""The claim agent's own OpenAPI document, which a Gateway turns into tools."""

import json
import re

from backend.routes.agent_api import AGENT_OPERATIONS
from backend.tests.agents_key import AGENTS_HEADERS
from backend.tests.stand_in_auth import signed_in

PATH = "/api/agent/openapi.json"


def operation_ids(document) -> set[str]:
    return {
        operation["operationId"]
        for methods in document["paths"].values()
        for operation in methods.values()
    }


def test_the_document_holds_the_eight_operations_and_no_others(anonymous):
    document = anonymous.get(PATH, headers=AGENTS_HEADERS).json()
    assert operation_ids(document) == AGENT_OPERATIONS
    assert len(AGENT_OPERATIONS) == 8
    assert document["openapi"].startswith("3.")


def test_a_handler_may_read_it_too(anonymous):
    assert anonymous.get(PATH, headers=signed_in()).status_code == 200
    assert anonymous.get(PATH).status_code == 401


def test_it_has_no_sign_in_no_key_and_no_servers(anonymous):
    document = anonymous.get(PATH, headers=AGENTS_HEADERS).json()
    text = json.dumps(document).lower()
    assert "securityschemes" not in text
    assert '"security"' not in text
    assert "servers" not in document
    assert "x-api-key" not in text


def test_each_operation_has_an_id_a_summary_and_only_required_inputs(anonymous):
    document = anonymous.get(PATH, headers=AGENTS_HEADERS).json()
    for methods in document["paths"].values():
        for operation in methods.values():
            assert operation["operationId"]
            assert operation["summary"]
            parameters = operation.get("parameters", [])
            assert all(p["required"] for p in parameters)
            assert {p["in"] for p in parameters} <= {"path"}


def test_every_reference_resolves_and_nothing_else_is_kept(anonymous):
    document = anonymous.get(PATH, headers=AGENTS_HEADERS).json()
    schemas = document["components"]["schemas"]
    used = set(re.findall(r"#/components/schemas/([\w.-]+)", json.dumps(document)))
    assert used == set(schemas)


def test_the_payment_amount_is_what_the_gateways_rule_reads(anonymous):
    document = anonymous.get(PATH, headers=AGENTS_HEADERS).json()
    body = document["paths"]["/api/claims/{claim_id}/payment"]["post"]["requestBody"]
    reference = body["content"]["application/json"]["schema"]["$ref"]
    schema = document["components"]["schemas"][reference.rsplit("/", 1)[1]]
    assert list(schema["properties"]) == ["amount"]


def test_no_response_is_declared_as_plain_text_which_a_gateway_refuses(anonymous):
    document = anonymous.get(PATH, headers=AGENTS_HEADERS).json()
    assert "text/plain" not in json.dumps(document)
    contents = document["paths"]["/api/documents/{document}/contents"]["get"]
    assert "application/json" in contents["responses"]["200"]["content"]


def test_a_decimal_is_a_plain_number_which_is_what_a_gateway_accepts(anonymous):
    document = anonymous.get(PATH, headers=AGENTS_HEADERS).json()
    schemas = document["components"]["schemas"]
    assert schemas["Amount"]["properties"]["amount"] == {
        "type": "number",
        "title": "Amount",
    }
    assert '"pattern"' not in json.dumps(document)


def test_the_apps_own_document_is_left_as_it_was(anonymous):
    before = json.dumps(anonymous.get("/openapi.json").json(), sort_keys=True)
    anonymous.get(PATH, headers=AGENTS_HEADERS)
    assert json.dumps(anonymous.get("/openapi.json").json(), sort_keys=True) == before
