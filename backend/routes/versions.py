"""The versions of the claim agent's configuration and of the recipe, with what each
changed, and the configuration an agent works with."""

from fastapi import APIRouter
from sqlalchemy import Connection

from backend import diffs, rules
from backend.documents import with_contents
from backend.routes.dependencies import AgentKey, Db, SignInRequired
from backend.routes.evaluations import round_scores
from backend.store import documents, versions
from backend.version_models import (
    Configuration,
    Recipe,
    RecipeDiff,
    Version,
    VersionDiff,
    VersionView,
)

router = APIRouter()


def configuration_of(version: Version) -> Configuration:
    """Only what the claim agent works with, which holds no score."""
    return Configuration(**version.model_dump(include=set(Configuration.model_fields)))


def served_configuration(version: Version, conn: Connection) -> Configuration:
    """The configuration as a claim agent is served it: its instructions end with the
    contents of both documents, which no version keeps."""
    instructions = with_contents(version.instructions, documents.all_documents(conn))
    return configuration_of(version).model_copy(update={"instructions": instructions})


@router.get(
    "/configurations/current",
    operation_id="get_current_configuration",
    dependencies=[AgentKey],
)
def get_current_configuration(conn: Db) -> Configuration:
    """Get the configuration the claim agent works with now."""
    return served_configuration(versions.current(conn), conn)


@router.get(
    "/runs/{run_id}/configuration",
    operation_id="get_run_configuration",
    dependencies=[AgentKey],
)
def get_run_configuration(run_id: str, conn: Db) -> Configuration:
    """Get the configuration a run's claim agents work with."""
    return served_configuration(versions.run_version(conn, run_id), conn)


@router.get("/versions", operation_id="list_versions", dependencies=[SignInRequired])
def list_versions(conn: Db) -> list[VersionView]:
    """List every version of the configuration, newest first."""
    stored = versions.all_versions(conn)
    current = versions.current(conn).version
    by_number = {version.version: version for version in stored}
    return [
        VersionView(
            **version.model_dump(exclude={"kept"}),
            standing=rules.standing(version, current),
            changed=rules.changed_parts(version, by_number.get(version.based_on or 0)),
            held_out=round_scores(conn, version.version, "held_out"),
        )
        for version in stored
    ]


@router.get(
    "/versions/{version}/diff",
    operation_id="get_version_diff",
    dependencies=[SignInRequired],
)
def get_version_diff(version: int, conn: Db) -> VersionDiff:
    """Get what a version changed from the one it was proposed from."""
    new = versions.version(conn, version)
    old = versions.version(conn, new.based_on) if new.based_on else new
    return VersionDiff(
        version=new.version,
        based_on=new.based_on,
        model_before=old.model,
        model_after=new.model,
        effort_before=old.effort,
        effort_after=new.effort,
        lines=diffs.compare(old.instructions, new.instructions),
    )


@router.get("/recipes", operation_id="list_recipes", dependencies=[SignInRequired])
def list_recipes(conn: Db) -> list[Recipe]:
    """List every version of the recipe, newest first."""
    return versions.all_recipes(conn)


@router.get(
    "/recipes/{version}/diff",
    operation_id="get_recipe_diff",
    dependencies=[SignInRequired],
)
def get_recipe_diff(version: int, conn: Db) -> RecipeDiff:
    """Get what a version of the recipe changed from the one before."""
    new = versions.recipe(conn, version)
    old = versions.recipe(conn, new.based_on) if new.based_on else new
    return RecipeDiff(
        version=new.version,
        based_on=new.based_on,
        lines=diffs.compare(old.text, new.text),
    )
