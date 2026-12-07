"""Which route the claim agent's tools take, read when a claim graph is built."""

import os

from agent.undercover.backend import Backend
from agent.undercover.direct_route import DirectRoute
from agent.undercover.gateway_route import GatewayRoute
from agent.undercover.signing import signer
from agent.undercover.tool_route import ToolRoute

GATEWAY_VARIABLE = "UNDERCOVER_GATEWAY_URL"
CONTEXT_VARIABLE = "UNDERCOVER_CONTEXT"
# Not "localhost", which Windows can take two seconds to connect to.
LOCAL_CONTEXT = "http://127.0.0.1:8006/mcp"


def choose_route(backend: Backend) -> ToolRoute:
    """The Gateway when its address is set, else the app and the context layer."""
    gateway = os.getenv(GATEWAY_VARIABLE)
    if gateway:
        return GatewayRoute(gateway, signer())
    return DirectRoute(backend, os.getenv(CONTEXT_VARIABLE, LOCAL_CONTEXT))
