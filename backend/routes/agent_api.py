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
        if kept:
            paths[path] = kept
    schemas = used_schemas(paths, document["components"]["schemas"])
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
