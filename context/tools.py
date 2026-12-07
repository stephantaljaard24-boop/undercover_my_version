"""The context layer's seven tools, as plain functions over what was read at import.
A call that can't be answered raises a ValueError that says why."""

from typing import Any

from context import documents, files
from context.answers import (
    ClaimRules,
    DocumentHits,
    Fact,
    Fields,
    Plan,
    ReferenceFacts,
    Section,
    SectionHit,
    Source,
    Term,
)

RECORDS = ("claim", "policy", "previous_claim")
PLANS = ("economy", "premium", "first")


def words_of(query: str) -> list[str]:
    """The words of a search, in lower case. A search needs at least one."""
    words = query.lower().split()
    if not words:
        raise ValueError("Give at least one word to search for")
    return words


def lookup_term(term: str) -> Term:
    """Look up a term the policy wording defines, in any case."""
    content, source = files.GLOSSARY
    entries = content["terms"]
    defined = [entry["term"] for entry in entries]
    for entry in entries:
        if entry["term"].lower() == term.strip().lower():
            return Term(
                term=entry["term"],
                found=True,
                definition=" ".join(entry["definition"].split()),
                sections=entry["sections"],
                defined_terms=defined,
                sources=[source],
            )
    return Term(
        term=term,
        found=False,
        definition="",
        sections=[],
        defined_terms=defined,
        sources=[source],
    )


def describe_fields(record: str) -> Fields:
    """Describe the fields of a claim, a policy or a previous_claim."""
    content, source = files.DATA_DICTIONARY
    for entry in content["records"]:
        if entry["record"] == record:
            return Fields(
                record=record,
                description=" ".join(entry["description"].split()),
                fields=entry["fields"],
                sources=[source],
            )
    raise ValueError(f"No record called {record}. The records are {', '.join(RECORDS)}")


def get_plan(plan: str) -> Plan:
    """Get a plan's limits, waiting periods and deductible: economy, premium, first."""
    content, source = files.PLANS
    for entry in content["plans"]:
        if entry["plan"] == plan:
            return Plan(
                plan=plan,
                details=entry,
                deductible_applies_to=content["deductible_applies_to"],
                add_ons=content["add_ons"],
                sources=[source],
            )
    raise ValueError(f"No plan called {plan}. The plans are {', '.join(PLANS)}")


def get_claim_rules() -> ClaimRules:
    """Get the rules claims operations applies to every claim."""
    content, source = files.CLAIM_RULES
    return ClaimRules(rules=content["rules"], sources=[source])


def search_reference_data(query: str) -> ReferenceFacts:
    """Search outside facts for events, places and products, by the words of a query."""
    content, source = files.REFERENCE_DATA
    words = words_of(query)
    facts = [
        Fact(topic=topic["topic"], fact=" ".join(fact.split()))
        for topic in content["topics"]
        for fact in topic["facts"]
        if all(word in fact.lower() for word in words)
    ]
    return ReferenceFacts(query=query, facts=facts, sources=[source])


def sources_of(sections: list[documents.Section]) -> list[Source]:
    """The sources of the files of some sections, each once."""
    named: dict[str, Source] = {}
    for section in sections:
        _, _, source = files.DOCUMENTS[section.document]
        named.setdefault(section.file, source)
    return list(named.values())


def search_documents(query: str) -> DocumentHits:
    """Search the policy wording and the claims manual for the words of a query."""
    found = documents.matching(" ".join(words_of(query)))
    hits = [SectionHit(**hit_of(section)) for section in found]
    return DocumentHits(query=query, hits=hits, sources=sources_of(found))


def hit_of(section: documents.Section) -> dict[str, Any]:
    return {
        "document": section.document,
        "number": section.number,
        "title": section.title,
        "file": section.file,
    }


def read_section(document: str, number: int) -> Section:
    """Read one numbered section of policy_wording or claims_manual, whole."""
    if document not in documents.SECTIONS:
        names = ", ".join(documents.SECTIONS)
        raise ValueError(f"No document called {document}. The documents are {names}")
    for section in documents.SECTIONS[document]:
        if section.number == number:
            return Section(
                document=document,
                number=number,
                title=section.title,
                text=section.text,
                sources=sources_of([section]),
            )
    raise ValueError(f"Section {number} of {document} not found")


TOOLS = [
    lookup_term,
    describe_fields,
    get_plan,
    get_claim_rules,
    search_reference_data,
    search_documents,
    read_section,
]
