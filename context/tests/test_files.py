"""The seven files as they are read: sources, decimals and sections."""

import json
from decimal import Decimal
from pathlib import Path

import pytest

from context import documents, files, tools
from context.files import FOLDER

SOURCES = {
    "data_dictionary.yaml": ("The data catalog", "Data governance"),
    "glossary.yaml": ("The policy wording, version 2026.1", "Legal"),
    "plans.yaml": ("Policy administration", "Product"),
    "claim_rules.yaml": ("Claims operations", "Head of claims operations"),
    "reference_data.yaml": ("Outside data providers", "Claims operations"),
    "policy_wording.md": ("Published policy documents", "Legal"),
    "claims_manual.md": ("Claims operations", "Head of claims operations"),
}


def all_sources():
    yaml_files = [
        files.DATA_DICTIONARY,
        files.GLOSSARY,
        files.PLANS,
        files.CLAIM_RULES,
        files.REFERENCE_DATA,
    ]
    return [source for _, source in yaml_files] + [
        source for _, _, source in files.DOCUMENTS.values()
    ]


def test_each_file_says_where_it_came_from():
    named = {source.file: (source.system, source.owner) for source in all_sources()}
    assert named == SOURCES
    assert all(source.reviewed.startswith("2026-") for source in all_sources())


def test_a_documents_front_matter_is_its_source_and_version_and_no_section():
    versions = {name: version for name, (_, version, _) in files.DOCUMENTS.items()}
    assert versions == {"policy_wording": "2026.1", "claims_manual": "2026.2"}
    for sections in documents.SECTIONS.values():
        assert all("source:" not in section.text for section in sections)
        assert all(not section.text.startswith("---") for section in sections)
    first = documents.SECTIONS["claims_manual"][0]
    assert (first.number, first.title) == (1, "Purpose and scope")


def test_every_section_is_tagged_with_its_document_number_title_and_file():
    for name, sections in documents.SECTIONS.items():
        numbers = [section.number for section in sections]
        assert numbers == list(range(1, len(numbers) + 1))
        assert {section.document for section in sections} == {name}
        assert all(
            section.text.startswith(f"## {section.number}. ") for section in sections
        )
        assert {section.file for section in sections} == {files.DOCUMENT_FILES[name]}


def test_an_amount_in_a_yaml_file_is_a_decimal_that_keeps_its_cents():
    plans, _ = files.PLANS
    premium = next(plan for plan in plans["plans"] if plan["plan"] == "premium")
    assert premium["trip_cancellation_max"] == Decimal("5000.00")
    assert isinstance(premium["deductible"], Decimal)
    assert str(premium["deductible"]) == "50.00"
    rules, _ = files.CLAIM_RULES
    assert not floats_in(rules)
    assert not floats_in(plans)


def floats_in(node) -> list:
    if isinstance(node, float):
        return [node]
    if isinstance(node, dict):
        node = list(node.values())
    if isinstance(node, list):
        return [found for item in node for found in floats_in(item)]
    return []


def test_the_files_are_read_once_not_for_each_call(monkeypatch):
    reads = []
    real = Path.read_text

    def counting(self, *args, **kwargs):
        reads.append(self)
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", counting)
    for _ in range(3):
        tools.lookup_term("deductible")
        tools.get_plan("economy")
        tools.search_documents("strike")
        tools.read_section("claims_manual", 14)
    assert [path for path in reads if FOLDER in path.parents] == []


def test_the_answers_are_json_with_exact_amounts():
    text = tools.get_plan("economy").model_dump_json()
    assert '"deductible":"100.00"' in text
    assert json.loads(text)["sources"][0]["file"] == "plans.yaml"


@pytest.mark.parametrize("document", files.DOCUMENT_FILES)
def test_contents_are_the_numbered_titles(document):
    lines = documents.contents(document).splitlines()
    assert lines[0].startswith("1. ")
    assert len(lines) == len(documents.SECTIONS[document])
