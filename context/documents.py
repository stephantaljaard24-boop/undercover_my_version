"""The policy wording and the claims manual, split once into numbered sections."""

import re
from dataclasses import dataclass

from context import files

HEADING = re.compile(r"^## (\d+)\. (.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Section:
    document: str
    number: int
    title: str
    text: str
    file: str


def split(document: str, text: str, file: str) -> list[Section]:
    """A document's sections, each from its heading to the next."""
    headings = list(HEADING.finditer(text))
    ends = [h.start() for h in headings[1:]] + [len(text)]
    return [
        Section(
            document, int(h.group(1)), h.group(2), text[h.start() : end].strip(), file
        )
        for h, end in zip(headings, ends, strict=True)
    ]


SECTIONS: dict[str, list[Section]] = {
    name: split(name, text, files.DOCUMENT_FILES[name])
    for name, (text, _, _) in files.DOCUMENTS.items()
}


def contents(document: str) -> str:
    """A document's numbered titles, one to a line."""
    return "\n".join(f"{s.number}. {s.title}" for s in SECTIONS[document])


def matching(query: str) -> list[Section]:
    """The sections, of either document, that contain every word of the query."""
    words = query.lower().split()
    return [
        section
        for sections in SECTIONS.values()
        for section in sections
        if all(word in section.text.lower() for word in words)
    ]
