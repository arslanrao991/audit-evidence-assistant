"""Unit tests for the local extractor's text heuristics (no PDF needed).

These test elements_from_pages() with plain strings that imitate what pypdf
returns for a page. Because reading the PDF is kept separate from
interpreting its text, we don't need any PDF files to test the logic.
"""

from audit_assistant.extract.pdf_local import elements_from_pages, heading_level, slugify
from audit_assistant.models import ElementKind


# Each HEADING_PATTERNS rule matches what it should, and ordinary sentences don't match.
def test_heading_levels():
    assert heading_level("PART III") == 1
    assert heading_level("3 Materiality") == 1
    assert heading_level("3.2 Performance materiality") == 2
    assert heading_level("3.2.1 Clearly trivial") == 3
    # Has a full stop -> a sentence, not a heading.
    assert heading_level("The threshold is 5% of overall materiality.") == 0


# Boilerplate removal: a header on all 4 pages and "Page n" footers disappear.
def test_repeated_header_footer_and_page_numbers_are_dropped():
    pages = [
        f"Firm Audit Manual - Internal\n{n} Section {n}\nBody text for section {n}.\nPage {n}"
        for n in range(1, 5)
    ]
    texts = [e.text for e in elements_from_pages(pages)]
    # any(...) is True if at least one item matches; `not any` means "none match".
    assert not any("Firm Audit Manual" in t for t in texts)
    assert not any(t.startswith("Page ") for t in texts)


# Paragraph rebuilding: a sentence wrapped over two lines becomes one paragraph.
def test_wrapped_lines_are_glued_into_one_paragraph():
    page = (
        "2.1 Understanding the entity\n"
        "The team documents the nature of the entity, its ownership and governance\n"  # wrapped line
        "structure and key revenue streams.\n"  # short + ends with "." -> paragraph ends
        "Inquiries are made of management.\n"
    )
    elements = elements_from_pages([page])
    assert [e.kind for e in elements] == [ElementKind.HEADING, ElementKind.PARAGRAPH, ElementKind.PARAGRAPH]
    assert elements[1].text.endswith("governance structure and key revenue streams.")


# Ids must be valid Azure AI Search keys: letters, digits, dashes only.
def test_slugify_is_search_key_safe():
    assert slugify("ISA 320 (Revised) Materiality.pdf") == "isa-320-revised-materiality-pdf"
