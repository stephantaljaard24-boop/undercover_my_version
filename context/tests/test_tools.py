"""Each tool, called against the real files in context/."""

import pytest

from context import tools


def files_of(answer) -> set[str]:
    return {source.file for source in answer.sources}


def test_a_term_is_found_in_any_case_with_its_definition_and_sections():
    for spelling in ("Deductible", "deductible", "DEDUCTIBLE", " deductible "):
        answer = tools.lookup_term(spelling)
        assert answer.found
        assert answer.term == "Deductible"
        assert "$100 on Economy" in answer.definition
        assert answer.sections == [1]
        assert files_of(answer) == {"glossary.yaml"}


def test_an_unknown_term_gets_the_terms_the_glossary_defines():
    answer = tools.lookup_term("Frobnicate")
    assert not answer.found
    assert answer.definition == ""
    assert "Deductible" in answer.defined_terms
    assert "Carrier" in answer.defined_terms
    assert files_of(answer) == {"glossary.yaml"}


@pytest.mark.parametrize("record", ["claim", "policy", "previous_claim"])
def test_the_fields_of_each_record(record):
    answer = tools.describe_fields(record)
    assert answer.record == record
    assert answer.fields
    assert all("field" in field and "meaning" in field for field in answer.fields)
    assert files_of(answer) == {"data_dictionary.yaml"}


def test_the_fields_of_a_record_that_does_not_exist_are_refused():
    with pytest.raises(ValueError, match="claim, policy, previous_claim"):
        tools.describe_fields("customer")


@pytest.mark.parametrize(
    ("plan", "deductible"),
    [("economy", "100.00"), ("premium", "50.00"), ("first", "0.00")],
)
def test_a_plan_with_its_limits_the_deductible_benefits_and_add_ons(plan, deductible):
    answer = tools.get_plan(plan)
    assert str(answer.details["deductible"]) == deductible
    assert "trip_delay_waiting_hours" in answer.details
    assert answer.deductible_applies_to == ["baggage", "emergency_medical"]
    assert {a["add_on"] for a in answer.add_ons} == {
        "adventure_sports",
        "pre_existing_waiver",
        "electronics_plus",
    }
    assert files_of(answer) == {"plans.yaml"}


def test_a_plan_that_does_not_exist_is_refused():
    with pytest.raises(ValueError, match="economy, premium, first"):
        tools.get_plan("gold")


def test_the_claim_rules():
    answer = tools.get_claim_rules()
    assert {rule["rule"] for rule in answer.rules} >= {
        "filing_window",
        "repeat_claims",
        "meals_without_receipts",
    }
    assert files_of(answer) == {"claim_rules.yaml"}


def test_reference_data_is_searched_by_every_word_in_any_case():
    answer = tools.search_reference_data("LISBON strike")
    assert answer.facts
    assert all(
        "lisbon" in f.fact.lower() and "strike" in f.fact.lower() for f in answer.facts
    )
    assert {fact.topic for fact in answer.facts} == {"events"}
    assert files_of(answer) == {"reference_data.yaml"}


def test_a_search_of_the_reference_data_that_finds_nothing_says_so():
    assert tools.search_reference_data("lisbon volcano").facts == []


def test_a_search_needs_a_word():
    for search in (tools.search_reference_data, tools.search_documents):
        with pytest.raises(ValueError, match="at least one word"):
            search("   ")


def test_the_documents_are_searched_with_each_section_naming_its_file():
    answer = tools.search_documents("repeat claims")
    assert answer.hits
    assert {hit.document for hit in answer.hits} <= {"policy_wording", "claims_manual"}
    assert all(hit.file.endswith(".md") for hit in answer.hits)
    assert files_of(answer) == {hit.file for hit in answer.hits}
    assert any(
        hit.document == "claims_manual" and hit.number == 9 for hit in answer.hits
    )


def test_a_search_of_the_documents_with_no_result_has_no_files():
    answer = tools.search_documents("zzzzqqqq")
    assert (answer.hits, answer.sources) == ([], [])


def test_a_section_is_read_whole_with_its_file_and_source():
    answer = tools.read_section("claims_manual", 14)
    assert (answer.title, answer.number) == ("Records", 14)
    assert answer.text.startswith("## 14. Records")
    assert "who or what made the decision" in answer.text
    assert files_of(answer) == {"claims_manual.md"}
    assert answer.sources[0].owner == "Head of claims operations"


def test_a_section_that_does_not_exist_or_a_document_that_does_not_exist_is_refused():
    with pytest.raises(ValueError, match="Section 99 of claims_manual not found"):
        tools.read_section("claims_manual", 99)
    with pytest.raises(ValueError, match="policy_wording, claims_manual"):
        tools.read_section("the_moon", 1)
