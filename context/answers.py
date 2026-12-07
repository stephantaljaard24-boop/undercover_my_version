"""The typed answers of the context layer's tools. Each says which files it came
from, with each file's system, owner and review date."""

from typing import Any

from pydantic import BaseModel


class Source(BaseModel):
    """A file of the context layer and where it came from."""

    file: str
    system: str
    owner: str
    reviewed: str


class Term(BaseModel):
    """A defined term, or, for a term the glossary doesn't define, the terms it does."""

    term: str
    found: bool
    definition: str
    sections: list[int]
    defined_terms: list[str]
    sources: list[Source]


class Fields(BaseModel):
    """The data dictionary's fields for one kind of record."""

    record: str
    description: str
    fields: list[dict[str, Any]]
    sources: list[Source]


class Plan(BaseModel):
    """One plan: its limits, waiting periods and deductible, and the add-ons."""

    plan: str
    details: dict[str, Any]
    deductible_applies_to: list[str]
    add_ons: list[dict[str, Any]]
    sources: list[Source]


class ClaimRules(BaseModel):
    """The rules claims operations applies to every claim."""

    rules: list[dict[str, Any]]
    sources: list[Source]


class Fact(BaseModel):
    topic: str
    fact: str


class ReferenceFacts(BaseModel):
    """The outside facts that contain every word of a search."""

    query: str
    facts: list[Fact]
    sources: list[Source]


class SectionHit(BaseModel):
    document: str
    number: int
    title: str
    file: str


class DocumentHits(BaseModel):
    """The sections of the documents that contain every word of a search."""

    query: str
    hits: list[SectionHit]
    sources: list[Source]


class Section(BaseModel):
    """One numbered section of a document, whole."""

    document: str
    number: int
    title: str
    text: str
    sources: list[Source]
