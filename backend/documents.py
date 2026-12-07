"""The documents the claim agent's instructions end with."""

from pydantic import BaseModel

TITLES = {"policy_wording": "policy wording", "claims_manual": "claims manual"}


class StoredDocument(BaseModel):
    """A document as it is kept: its name, its version and its numbered titles."""

    name: str
    version: str
    contents: str


def with_contents(instructions: str, documents: list[StoredDocument]) -> str:
    """The instructions ending with the contents of each document."""
    parts = [instructions.rstrip()]
    for document in documents:
        title = f"Contents of the {TITLES[document.name]}, version {document.version}"
        parts.append(f"## {title}\n\n{document.contents}")
    return "\n\n".join(parts) + "\n"
