"""The queries for the versions of the configuration and of the recipe."""

from sqlalchemy import Connection, select

from backend.schema import recipes, runs, versions
from backend.store.statements import found, one
from backend.version_models import Recipe, Version


def current(conn: Connection) -> Version:
    """The newest version the rule kept, which the claim agent works with."""
    query = select(versions).where(versions.c.kept).order_by(versions.c.version.desc())
    return Version(**conn.execute(query.limit(1)).mappings().one())


def version(conn: Connection, number: int) -> Version:
    """One version, or a 404."""
    query = select(versions).where(versions.c.version == number)
    return Version(**found(one(conn, query), f"Version {number}"))


def all_versions(conn: Connection) -> list[Version]:
    """Every version, newest first."""
    query = select(versions).order_by(versions.c.version.desc())
    return [Version(**row) for row in conn.execute(query).mappings()]


def run_version(conn: Connection, run_id: str) -> Version:
    """The version a run works with, or a 404 for no such run."""
    query = (
        select(versions)
        .join(runs, runs.c.version == versions.c.version)
        .where(runs.c.run_id == run_id)
    )
    return Version(**found(one(conn, query), run_id))


def recipe(conn: Connection, number: int) -> Recipe:
    query = select(recipes).where(recipes.c.version == number)
    return Recipe(**found(one(conn, query), f"Recipe version {number}"))


def all_recipes(conn: Connection) -> list[Recipe]:
    """Every version of the recipe, newest first. The first one listed is in use."""
    query = select(recipes).order_by(recipes.c.version.desc())
    return [Recipe(**row) for row in conn.execute(query).mappings()]
