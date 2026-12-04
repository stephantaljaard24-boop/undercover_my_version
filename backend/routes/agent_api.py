"""The claim agent's own API: the eight operations it works with, as an OpenAPI
document that an AgentCore Gateway can turn into tools."""

import copy
import json
import re
from typing import Any

from fastapi import APIRouter, Request

from backend.routes.dependencies import KeyOrSignedIn

# The operations the claim agent's tools are, and the only ones in its document.
AGENT_OPERATIONS = {
    "get_claim",
    "get_policy",
    "get_customer",
    "get_contents",
    "read_section",
    "calculate_payout",
    "record_decision",
    "pay_claim",
}
SCHEMA = re.compile(r"#/components/schemas/([\w.-]+)")

router = APIRouter()


def used_schemas(paths: dict[str, Any], schemas: dict[str, Any]) -> dict[str, Any]:
    """The schemas the paths use, and the ones those use in turn."""
    wanted: set[str] = set()
    pending = [json.dumps(paths)]
    while pending:
        for name in SCHEMA.findall(pending.pop()):
            if name not in wanted:
                wanted.add(name)
                pending.append(json.dumps(schemas[name]))
    return {name: schemas[name] for name in schemas if name in wanted}


def declared_as_json(content: dict[str, Any]) -> None:
    """Declare a plain text response as JSON, which is the nearest type that a
    Gateway accepts. The routes themselves still answer in plain text."""
    if "text/plain" in content:
        content.setdefault("application/json", content["text/plain"])
        del content["text/plain"]


def decimals_as_numbers(node: Any) -> None:
    """Declare a decimal as a plain number. FastAPI describes a Decimal as a number
    or a numeric string, and a Gateway reads that choice as an object and refuses
    the number it is sent. The routes still accept both."""
    if isinstance(node, dict):
        choices = node.get("anyOf")
        if isinstance(choices, list):
            by_type = {choice.get("type"): choice for choice in choices}
            is_decimal = (
                len(by_type) == len(choices)
                and by_type.keys() == {"number", "string"}
                and "pattern" in by_type["string"]
            )
            if is_decimal:
                del node["anyOf"]
                node |= by_type["number"]
        for value in node.values():
            decimals_as_numbers(value)
    elif isinstance(node, list):
        for value in node:
            decimals_as_numbers(value)


def only_the_agents(document: dict[str, Any]) -> dict[str, Any]:
    """The app's document with the agent's operations alone, and no sign-in, which
    the Gateway puts in front of them."""
    paths: dict[str, Any] = {}
    for path, methods in copy.deepcopy(document["paths"]).items():
        kept = {
            method: operation
            for method, operation in methods.items()
            if operation["operationId"] in AGENT_OPERATIONS
        }
        for operation in kept.values():
            operation.pop("security", None)
            for response in operation.get("responses", {}).values():
                declared_as_json(response.get("content", {}))
        if kept:
            paths[path] = kept
    schemas = copy.deepcopy(used_schemas(paths, document["components"]["schemas"]))
    decimals_as_numbers(schemas)
    decimals_as_numbers(paths)
    return {
        "openapi": document["openapi"],
        "info": {
            "title": "UnderCover claim agent",
            "version": document["info"]["version"],
        },
        "paths": paths,
        "components": {"schemas": schemas},
    }


@router.get(
    "/agent/openapi.json", operation_id="get_agent_api", dependencies=[KeyOrSignedIn]
)
def get_agent_api(request: Request) -> dict[str, Any]:
    """Get the OpenAPI document of the claim agent's eight operations."""
    return only_the_agents(request.app.openapi())
