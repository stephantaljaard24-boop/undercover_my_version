"""The context layer's layout: it reads files and imports nothing of the product."""

import ast
from pathlib import Path

CONTEXT = Path(__file__).parent.parent
SOURCES = [p for p in CONTEXT.glob("*.py")]
MAX_LINES = 300
VAGUE_NAMES = {"main.py", "utils.py", "helpers.py", "runner.py"}


def imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def test_the_context_layer_imports_neither_the_backend_nor_the_agent():
    assert [p.name for p in SOURCES if imports(p) & {"backend", "agent"}] == []


def test_files_are_named_for_their_job_and_stay_small():
    assert [p.name for p in SOURCES if p.name in VAGUE_NAMES] == []
    long = [
        p.name for p in SOURCES if len(p.read_text("utf-8").splitlines()) > MAX_LINES
    ]
    assert long == []


def test_the_context_layer_needs_only_what_its_group_installs():
    group = {"mcp", "mangum", "yaml", "pydantic", "uvicorn"}
    outside = {"context"} | set(__import__("sys").stdlib_module_names)
    assert {m for p in SOURCES for m in imports(p)} - group - outside == set()
