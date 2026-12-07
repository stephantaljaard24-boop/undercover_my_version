"""Tools whose refusals go back to the model as text."""

from collections.abc import Callable
from typing import Any

from langchain_core.tools import BaseTool, tool


def text_tool(function: Callable[..., Any]) -> BaseTool:
    """Make a tool from a function. A ToolException it raises becomes its answer."""
    built = tool(function)
    built.handle_tool_error = True
    return built


def artifact_tool(function: Callable[..., Any]) -> BaseTool:
    """A text tool that gives its answer and an artifact: what the answer came from,
    which goes to the step and not to the model. It returns (answer, artifact)."""
    built = tool(function, response_format="content_and_artifact")
    built.handle_tool_error = True
    return built


def documented_tool(function: Callable[..., Any]) -> BaseTool:
    """A text tool whose docstring describes each argument too."""
    built = tool(function, parse_docstring=True)
    built.handle_tool_error = True
    return built
