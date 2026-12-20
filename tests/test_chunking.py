"""Unit tests for the chunker.

No PDFs and no Azure: we build ExtractedDocuments by hand, so each test pins
down exactly one rule from the chunking module docstring.
"""

import pytest

from audit_assistant.chunking import chunk_document, split_long_text, split_table
from audit_assistant.models import Element, ElementKind, ExtractedDocument
from audit_assistant.tokens import count_tokens

H, P, T = ElementKind.HEADING, ElementKind.PARAGRAPH, ElementKind.TABLE


def make_doc(*elements: Element) -> ExtractedDocument:
    return ExtractedDocument(
        doc_id="manual", title="Manual", source_file="manual.pdf",
        page_count=max(e.page for e in elements), elements=list(elements), extractor="test",
    )


def sentence(i: int) -> str:
    return f"Sentence number {i} explains an audit procedure in some detail."


def test_heading_always_starts_a_new_chunk():
    doc = make_doc(
        Element(kind=H, text="3 Materiality", page=1, level=1),
        Element(kind=P, text="Overall materiality text.", page=1),
        Element(kind=H, text="3.2 Performance materiality", page=1, level=2),
        Element(kind=P, text="Performance materiality text.", page=1),
    )
    chunks = chunk_document(doc)
    assert [c.content for c in chunks] == ["Overall materiality text.", "Performance materiality text."]


def test_section_path_tracks_heading_levels():
    doc = make_doc(
        Element(kind=H, text="2 Planning", page=1, level=1),
        Element(kind=H, text="2.1 Entity", page=1, level=2),
        Element(kind=P, text="Entity text.", page=1),
        Element(kind=H, text="2.2 Risk", page=2, level=2),  # sibling replaces 2.1
        Element(kind=P, text="Risk text.", page=2),
        Element(kind=H, text="3 Materiality", page=3, level=1),  # new top level clears both
        Element(kind=P, text="Materiality text.", page=3),
    )
    paths = [c.section_path for c in chunk_document(doc)]
    assert paths == [["2 Planning", "2.1 Entity"], ["2 Planning", "2.2 Risk"], ["3 Materiality"]]


def test_embed_text_carries_breadcrumb_but_content_does_not():
    doc = make_doc(
        Element(kind=H, text="3 Materiality", page=1, level=1),
        Element(kind=P, text="The threshold is 5%.", page=1),
    )
    chunk = chunk_document(doc)[0]
    assert chunk.content == "The threshold is 5%."
    assert chunk.embed_text.startswith("Manual > 3 Materiality")


def test_long_section_is_split_within_budget_with_overlap():
    paragraphs = [Element(kind=P, text=" ".join(sentence(i) for i in range(n, n + 5)), page=1) for n in range(0, 100, 5)]
    doc = make_doc(Element(kind=H, text="4 Evidence", page=1, level=1), *paragraphs)
    chunks = chunk_document(doc, max_tokens=120, overlap_tokens=20)

    assert len(chunks) > 1
    assert all(c.token_count <= 120 + 5 for c in chunks)  # small slack: joining adds separators
    # Overlap: the start of chunk N+1 repeats the end of chunk N.
    for prev, nxt in zip(chunks, chunks[1:]):
        assert nxt.content.split("\n\n")[0] in prev.content


def test_no_overlap_only_chunk_at_section_end():
    paragraphs = [Element(kind=P, text=" ".join(sentence(i) for i in range(n, n + 5)), page=1) for n in range(0, 30, 5)]
    doc = make_doc(
        Element(kind=H, text="A", page=1, level=1), *paragraphs,
        Element(kind=H, text="B", page=2, level=1), Element(kind=P, text="B text.", page=2),
    )
    chunks = chunk_document(doc, max_tokens=120, overlap_tokens=20)
    section_a = [c for c in chunks if c.section_path == ["A"]]
    # Every chunk in A must contain at least some text that is not in the previous chunk.
    for prev, nxt in zip(section_a, section_a[1:]):
        assert nxt.content not in prev.content


def test_tables_are_kept_whole_as_their_own_chunk():
    table = "| Benchmark | Range |\n| --- | --- |\n| Profit before tax | 5% - 10% |\n| Revenue | 0.5% - 1% |"
    doc = make_doc(
        Element(kind=H, text="3.1 Overall", page=4, level=2),
        Element(kind=P, text="Intro to the table.", page=4),
        Element(kind=T, text=table, page=4),
        Element(kind=P, text="After the table.", page=4),
    )
    chunks = chunk_document(doc)
    assert [c.content_type for c in chunks] == [P, T, P]
    assert chunks[1].content == table


def test_huge_table_is_split_by_rows_with_header_repeated():
    rows = "\n".join(f"| Item {i} | {i * 1000} |" for i in range(200))
    table = f"| Item | Amount |\n| --- | --- |\n{rows}"
    parts = split_table(table, max_tokens=150)
    assert len(parts) > 1
    assert all(p.startswith("| Item | Amount |\n| --- | --- |") for p in parts)
    assert all(count_tokens(p) <= 150 for p in parts)


def test_pages_are_recorded_across_page_breaks():
    doc = make_doc(
        Element(kind=H, text="4 Evidence", page=6, level=1),
        Element(kind=P, text="Starts on page six.", page=6),
        Element(kind=P, text="Continues on page seven.", page=7),
    )
    chunk = chunk_document(doc)[0]
    assert (chunk.page_start, chunk.page_end) == (6, 7)


def test_chunk_ids_are_deterministic():
    doc = make_doc(Element(kind=H, text="1 Intro", page=1, level=1), Element(kind=P, text="Hello.", page=1))
    assert [c.id for c in chunk_document(doc)] == [c.id for c in chunk_document(doc)] == ["manual-0000"]


def test_one_giant_sentence_is_split_by_words():
    giant = " ".join(["word"] * 1000)  # no punctuation at all, like some legal clauses
    parts = split_long_text(giant, max_tokens=100)
    assert len(parts) > 1 and all(count_tokens(p) <= 100 for p in parts)


def test_overlap_must_be_smaller_than_chunk():
    with pytest.raises(ValueError):
        chunk_document(make_doc(Element(kind=P, text="x", page=1)), max_tokens=50, overlap_tokens=50)
