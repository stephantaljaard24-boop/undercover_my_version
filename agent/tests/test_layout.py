"""The agent's layout: what imports what, where the backend is named, file size."""

import ast
import re
from pathlib import Path

from agent.undercover.backend import Backend
from agent.undercover.backend_connection import BackendConnection
from agent.undercover.improver_backend import ImproverBackend

AGENT = Path(__file__).parent.parent
FILES = [p for p in AGENT.rglob("*.py") if p.name != "test_layout.py"]
SOURCES = [p for p in FILES if "tests" not in p.parts]
HARNESS = [p for p in SOURCES if p.parent == AGENT / "harness"]
# Matched by folder, because the repository may be in a folder of the same name.
UNDERCOVER = [p for p in SOURCES if p.parent == AGENT / "undercover"]
DISPATCHER = AGENT / "dispatcher.py"
# The sixth part: the improver and its rounds of work.
IMPROVER = [AGENT / "improver.py", AGENT / "round_work.py"]
IMPROVERS = ("agent.improver", "agent.round_work")
MAX_LINES = 300
BACKEND_PATH = re.compile(
    r"/api/(claims|policies|customers|documents|instructions|runs|dispatches|"
    r"evaluations|configurations|versions|recipes|rounds|settings)"
)
VAGUE_NAMES = {"main.py", "utils.py", "helpers.py", "runner.py"}
ENTRY_POINTS = ("agent.__main__", "agent.service")
SERVICE_PATHS = {
    "/api/health",
    "/api/claims/{claim_id}/resume",
    "/api/dispatches",
    "/api/evaluations",
    "/api/rounds",
    "/api/rounds/{round_id}/proposals/{number}/approve",
    "/api/rounds/{round_id}/proposals/{number}/reject",
    "/api/rounds/{round_id}/stop",
}


def imports(path: Path) -> set[str]:
    """Return the modules a file imports, as dotted names."""
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def importing(files: list[Path], *prefixes: str) -> list[str]:
    """The files that import any module that is, or is inside, one of the prefixes."""
    return [
        p.name
        for p in files
        if any(i == x or i.startswith(f"{x}.") for i in imports(p) for x in prefixes)
    ]


def test_the_harness_imports_nothing_above_it():
    above = (
        "agent.undercover",
        "agent.dispatcher",
        *IMPROVERS,
        *ENTRY_POINTS,
        "backend",
    )
    assert importing(HARNESS, *above) == []


def test_the_product_imports_neither_the_dispatcher_nor_an_entry_point():
    above = ("agent.dispatcher", *IMPROVERS, *ENTRY_POINTS)
    assert importing(UNDERCOVER, *above) == []


def test_the_dispatcher_does_not_import_the_claim_agent():
    claim_agent = ("agent.undercover.claim_agent", "agent.undercover.claim_graph")
    assert importing([DISPATCHER], *claim_agent, *IMPROVERS, *ENTRY_POINTS) == []


def test_only_the_round_work_and_the_service_import_the_dispatcher():
    importers = importing(SOURCES, "agent.dispatcher")
    assert sorted(importers) == ["round_work.py", "service.py"]


def test_the_improver_is_handed_what_evaluates_a_version():
    assert importing(IMPROVER[:1], "agent.dispatcher", "agent.round_work") == []
    assert importing(IMPROVER, *ENTRY_POINTS) == []


def test_only_the_improvers_modules_import_its_client():
    importers = importing(SOURCES, "agent.undercover.improver_backend")
    assert sorted(importers) == ["improver.py", "round_work.py"]


def test_the_claim_agents_client_can_do_nothing_the_improvers_does():
    """So the claim agent has no way to a score or a handler's decision."""
    shared = set(dir(BackendConnection))
    improvers = set(dir(ImproverBackend)) - shared
    claims = set(dir(Backend)) - shared
    assert improvers & claims == set()
    assert not [name for name in claims if re.search("result|round_|score", name)]


def test_the_improvers_client_records_rounds_and_nothing_else():
    """No operation of it changes the settings, the models allowed, the evaluation
    sets or the judge."""
    text = (AGENT / "undercover" / "improver_backend.py").read_text("utf-8")
    named = set(re.findall(r'"(/api/[^"]*)"', text))
    assert named == {"/api/instructions/improver", "/api/runs/rounds"}


def test_nothing_in_the_agent_imports_the_backend_server():
    assert importing(SOURCES, "backend") == []


def test_nothing_imports_an_entry_point():
    assert importing(SOURCES, *ENTRY_POINTS) == []


def test_files_are_named_for_their_job_and_stay_small():
    assert [p.name for p in SOURCES if p.name in VAGUE_NAMES] == []
    long = [
        p.name for p in SOURCES if len(p.read_text("utf-8").splitlines()) > MAX_LINES
    ]
    assert long == []


def test_the_backend_is_named_only_in_its_client():
    named = [
        p.name for p in FILES if BACKEND_PATH.search(p.read_text(encoding="utf-8"))
    ]
    # The stand-in Gateway and its test name them too: the stand-in forwards the
    # app's tools to the app, as the real Gateway does.
    assert sorted(named) == [
        "backend.py",
        "improver_backend.py",
        "service.py",
        "stand_in_gateway.py",
        "test_gateway_route.py",
    ]
    uses_httpx = [p.name for p in FILES if "httpx" in p.read_text(encoding="utf-8")]
    assert sorted(uses_httpx) == [
        "backend_connection.py",
        "gateway_route.py",
        "mcp_calls.py",
        "signing.py",
        "stubs.py",
        "test_context_tools.py",
        "test_gateway_route.py",
    ]


def test_each_route_is_one_module_and_its_settings_are_read_in_one_place():
    text = {p.name: p.read_text(encoding="utf-8") for p in SOURCES}
    for variable in ("UNDERCOVER_GATEWAY_URL", "UNDERCOVER_CONTEXT", "UNDERCOVER_API"):
        named = [name for name, source in text.items() if variable in source]
        assert named == [
            "backend_connection.py"
            if variable == "UNDERCOVER_API"
            else "route_choice.py"
        ], variable
    assert sorted(importing(UNDERCOVER, "agent.undercover.mcp_calls")) == [
        "direct_route.py",
        "gateway_route.py",
    ]
    assert importing(UNDERCOVER, "agent.undercover.signing") == ["route_choice.py"]
    assert importing(UNDERCOVER, "agent.undercover.gateway_route") == [
        "route_choice.py"
    ]
    assert importing(UNDERCOVER, "agent.undercover.direct_route") == ["route_choice.py"]


def test_the_memory_is_chosen_and_reached_in_one_module():
    named = [p.name for p in SOURCES if "UNDERCOVER_MEMORY_ID" in p.read_text("utf-8")]
    assert named == ["customer_memory.py"]
    assert importing(SOURCES, "langgraph_checkpoint_aws") == ["customer_memory.py"]


def test_an_amount_is_made_a_float_in_one_place_only():
    floats = [p.name for p in SOURCES if "float(" in p.read_text(encoding="utf-8")]
    assert floats == ["gateway_route.py"]


def test_nothing_in_the_agent_reads_an_evaluation():
    reading = re.compile(r"""/api/evaluations|/evaluation["'?]|get_evaluation""")
    named = [p.name for p in SOURCES if reading.search(p.read_text("utf-8"))]
    # The service names only its own route, which starts an evaluation.
    assert named == ["service.py"]
    service = (AGENT / "service.py").read_text(encoding="utf-8")
    assert service.count("/api/evaluations") == 1
    assert '@app.post("/api/evaluations"' in service


def test_the_service_names_only_its_own_paths():
    text = (AGENT / "service.py").read_text(encoding="utf-8")
    assert set(re.findall(r'"(/api/[^"]*)"', text)) == SERVICE_PATHS
