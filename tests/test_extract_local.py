"""Unit tests for the local extractor's text heuristics (no PDF needed)."""

from audit_assistant.extract.pdf_local import elements_from_pages, heading_level, slugify
from audit_assistant.models import ElementKind


def test_heading_levels():
    assert heading_level("PART III") == 1
    assert heading_level("3 Materiality") == 1
    assert heading_level("3.2 Performance materiality") == 2
    assert heading_level("3.2.1 Clearly trivial") == 3
    assert heading_level("The threshold is 5% of overall materiality.") == 0


def test_repeated_header_footer_and_page_numbers_are_dropped():
    pages = [
        f"Firm Audit Manual - Internal\n{n} Section {n}\nBody text for section {n}.\nPage {n}"
        for n in range(1, 5)
    ]
    texts = [e.text for e in elements_from_pages(pages)]
    assert not any("Firm Audit Manual" in t for t in texts)
    assert not any(t.startswith("Page ") for t in texts)


def test_wrapped_lines_are_glued_into_one_paragraph():
    page = (
        "2.1 Understanding the entity\n"
        "The team documents the nature of the entity, its ownership and governance\n"
        "structure and key revenue streams.\n"
        "Inquiries are made of management.\n"
    )
    elements = elements_from_pages([page])
    assert [e.kind for e in elements] == [ElementKind.HEADING, ElementKind.PARAGRAPH, ElementKind.PARAGRAPH]
    assert elements[1].text.endswith("governance structure and key revenue streams.")


def test_slugify_is_search_key_safe():
    assert slugify("ISA 320 (Revised) Materiality.pdf") == "isa-320-revised-materiality-pdf"
