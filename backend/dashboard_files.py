"""The dashboard's build, served by the backend when there is one, so a single
address serves both halves."""

from http import HTTPMethod
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse

FOLDER = Path(__file__).parent.parent / "dashboard" / "dist"
INDEX = "index.html"
API = "api"


def dashboard_file(request: Request, path: str) -> FileResponse:
    """The file at a path inside the build, else the dashboard's one page, which
    shows whichever page the path names. Anything under /api/ is not the dashboard's,
    and nor is a request that changes something."""
    folder = FOLDER.resolve()
    if path == API or path.startswith(f"{API}/") or request.method != HTTPMethod.GET:
        raise HTTPException(404)
    if not folder.is_dir():
        raise HTTPException(404)
    wanted = (folder / path).resolve()
    if wanted.is_file() and wanted.is_relative_to(folder):
        return FileResponse(wanted)
    if not (folder / INDEX).is_file():
        raise HTTPException(404)
    return FileResponse(folder / INDEX)


def serve_dashboard(app: FastAPI) -> None:
    """Add the last route of the app: every other GET goes to the dashboard."""
    app.add_api_route(
        "/{path:path}",
        dashboard_file,
        methods=[method.value for method in HTTPMethod],
        include_in_schema=False,
    )
