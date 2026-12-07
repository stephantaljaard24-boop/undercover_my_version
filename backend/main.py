"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from importlib import import_module

from fastapi import FastAPI
from mangum import Mangum

from backend.dashboard_files import serve_dashboard
from backend.db import tables_exist
from backend.routes import (
    agent_api,
    claims,
    dispatches,
    evaluations,
    handlers,
    improver_results,
    records,
    round_evaluations,
    round_records,
    rounds,
    runs,
    settings,
    versions,
)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if not tables_exist():
        # Seeding reads context/, which the Lambda package leaves out, so it is
        # loaded only when it runs.
        import_module("backend.seed").seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)

for module in (
    agent_api,
    claims,
    records,
    runs,
    dispatches,
    evaluations,
    handlers,
    settings,
    versions,
    rounds,
    round_records,
    round_evaluations,
    improver_results,
):
    app.include_router(module.router, prefix="/api")


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


serve_dashboard(app)

# The entry point of AWS Lambda. Lambda doesn't run the app's startup, so the
# database has to be seeded elsewhere.
handler = Mangum(app, lifespan="off")
