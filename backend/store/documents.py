"""The policy wording and the claims manual that seeding loaded."""

from sqlalchemy import Connection, select

from backend.documents import StoredDocument
from backend.schema import documents


def all_documents(conn: Connection) -> list[StoredDocument]:
    """Both documents, with their versions and contents, the wording first."""
    query = select(documents.c.name, documents.c.version, documents.c.contents)
    stored = [StoredDocument(**row) for row in conn.execute(query).mappings()]
    return sorted(stored, key=lambda document: document.name, reverse=True)


def version_of(conn: Connection, name: str) -> str:
    """The version of one document."""
    query = select(documents.c.version).where(documents.c.name == name)
    return conn.execute(query).scalar_one()
