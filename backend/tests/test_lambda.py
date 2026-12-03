"""The backend as AWS Lambda runs it: the handler for a Function URL, the
dashboard's files, no startup, and the database's settings."""

import asyncio
import json
import os
from typing import Any, cast

import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool, QueuePool

from backend import agent_key, dashboard_files, db
from backend.main import handler
from backend.tests.agents_key import AGENT_KEY
from backend.tests.stand_in_auth import signed_in


def function_url_event(path: str, headers: dict[str, str] | None = None) -> dict:
    """A request as a Lambda Function URL sends it (payload format 2.0)."""
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "abc.lambda-url.us-east-1.on.aws", **(headers or {})},
        "requestContext": {
            "domainName": "abc.lambda-url.us-east-1.on.aws",
            "http": {
                "method": "GET",
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "203.0.113.9",
                "userAgent": "a test",
            },
            "stage": "$default",
        },
        "isBase64Encoded": False,
    }


def call(path: str, headers: dict[str, str] | None = None) -> dict:
    """Invoke the handler on a loop of its own: Mangum asks for the thread's loop,
    which an earlier test may have closed."""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return handler(function_url_event(path, headers), cast(Any, None))
    finally:
        loop.close()
        asyncio.set_event_loop(None)


@pytest.fixture
def dashboard(tmp_path, monkeypatch):
    """A stand-in for the dashboard's build, and a file outside it."""
    build = tmp_path / "dist"
    (build / "assets").mkdir(parents=True)
    (build / "index.html").write_text("<html>the dashboard</html>", encoding="utf-8")
    (build / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("not for the web", encoding="utf-8")
    monkeypatch.setattr(dashboard_files, "FOLDER", build)
    return build


def test_the_health_check_answers_through_the_handler(anonymous):
    answer = call("/api/health")
    assert answer["statusCode"] == 200
    assert json.loads(answer["body"]) == {"status": "ok"}


def test_the_dashboard_page_is_served_for_its_paths(anonymous, dashboard):
    for path in ["/", "/claims/CLM-1001", "/improvement"]:
        answer = call(path)
        assert answer["statusCode"] == 200, path
        assert answer["body"] == "<html>the dashboard</html>"


def test_a_file_of_the_build_is_served_at_its_own_path(anonymous, dashboard):
    answer = call("/assets/app.js")
    assert (answer["statusCode"], answer["body"]) == (200, "console.log(1)")


def test_an_unknown_api_path_is_a_json_404_not_the_dashboard(anonymous, dashboard):
    answer = call("/api/nothing-here")
    assert answer["statusCode"] == 404
    assert json.loads(answer["body"]) == {"detail": "Not Found"}


def test_without_a_build_a_path_outside_the_api_is_a_json_404(
    anonymous, monkeypatch, tmp_path
):
    monkeypatch.setattr(dashboard_files, "FOLDER", tmp_path / "no-build")
    answer = call("/claims/CLM-1001")
    assert answer["statusCode"] == 404
    assert json.loads(answer["body"]) == {"detail": "Not Found"}


@pytest.mark.parametrize(
    "path",
    [
        "/../secret.txt",
        "/%2e%2e/secret.txt",
        "/assets/../../secret.txt",
        "/../backend/main.py",
    ],
)
def test_a_path_out_of_the_build_never_serves_a_file_outside_it(
    anonymous, dashboard, path
):
    answer = call(path)
    assert "not for the web" not in answer["body"]
    assert "Mangum" not in answer["body"]


def test_the_apps_own_pages_come_before_the_dashboards(anonymous, dashboard):
    assert json.loads(call("/openapi.json")["body"])["info"]["title"] == "UnderCover"
    assert call("/docs")["statusCode"] == 200


def test_the_app_answers_with_no_startup_hook_having_run(anonymous):
    handled = call("/api/claims", {"x-api-key": AGENT_KEY})
    assert handled["statusCode"] == 200
    assert len(json.loads(handled["body"])) == 26


def test_the_app_needs_only_its_database_the_sign_in_and_the_key(
    anonymous, monkeypatch
):
    """Nothing else is read to serve a claim: not the model's key, nor the judge's,
    nor the agent's address, nor Langfuse's."""
    kept = {
        name: os.environ[name]
        for name in ["UNDERCOVER_DB", "VITE_SUPABASE_URL", agent_key.VARIABLE]
    }
    monkeypatch.setattr(os, "environ", dict(kept))
    token = signed_in()["Authorization"]
    answer = call("/api/claims/CLM-1001", {"authorization": token})
    assert answer["statusCode"] == 200
    assert json.loads(answer["body"])["claim_id"] == "CLM-1001"


def test_on_lambda_postgres_opens_a_connection_for_each_request(
    monkeypatch,
):
    monkeypatch.setenv("AWS_LAMBDA_FUNCTION_NAME", "undercover")
    settings = db.postgres_settings()
    assert settings["poolclass"] is NullPool
    assert settings["connect_args"]["prepare_threshold"] is None
    assert settings["connect_args"]["options"] == "-c search_path=undercover"
    db.make_engine.cache_clear()
    url = make_url("postgresql+psycopg://user:pw@db.example:6543/postgres")
    assert isinstance(db.make_engine(url).pool, NullPool)
    db.make_engine.cache_clear()


def test_elsewhere_postgres_keeps_four_connections(monkeypatch):
    monkeypatch.delenv("AWS_LAMBDA_FUNCTION_NAME", raising=False)
    settings = db.postgres_settings()
    assert "poolclass" not in settings
    assert settings["pool_size"] == db.POOL_SIZE == 4
    assert "prepare_threshold" not in settings["connect_args"]
    db.make_engine.cache_clear()
    url = make_url("postgresql+psycopg://user:pw@db.example:5432/postgres")
    assert isinstance(db.make_engine(url).pool, QueuePool)
    db.make_engine.cache_clear()
