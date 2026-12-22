"""Unit tests for the chunker.

No PDFs and no Azure: we build ExtractedDocuments by hand, so each test pins
down exactly one rule from the chunking module docstring.

How pytest works, in short: it finds files named test_*.py, runs every
function named test_*, and a test passes if no `assert` fails and no
exception escapes. Run them with `pytest` (or `pytest -v` to see each name).
"""

import pytest

from audit_assistant.chunking import chunk_document, split_long_text, split_table
from audit_assistant.models import Element, ElementKind, ExtractedDocument
from audit_assistant.tokens import count_tokens

# Short aliases so the test documents below stay readable.
H, P, T = ElementKind.HEADING, ElementKind.PARAGRAPH, ElementKind.TABLE


def make_doc(*elements: Element) -> ExtractedDocument:
    """Test helper: wrap some elements in a minimal ExtractedDocument.

    `*elements` collects any number of positional arguments into a tuple, so a
    test can write make_doc(el1, el2, el3).
    """
    return ExtractedDocument(
        doc_id="manual", title="Manual", source_file="manual.pdf",
        page_count=max(e.page for e in elements), elements=list(elements), extractor="test",
    )


def sentence(i: int) -> str:
    """A unique filler sentence, so we can tell chunks apart and check overlap."""
    return f"Sentence number {i} explains an audit procedure in some detail."


# Rule 1: a heading always closes the current chunk.
def test_heading_always_starts_a_new_chunk():
    doc = make_doc(
        Element(kind=H, text="3 Materiality", page=1, level=1),
        Element(kind=P, text="Overall materiality text.", page=1),
        Element(kind=H, text="3.2 Performance materiality", page=1, level=2),
        Element(kind=P, text="Performance materiality text.", page=1),
    )
    chunks = chunk_document(doc)
    # Two small paragraphs would easily fit in one 500-token chunk, but the
    # heading between them must force two chunks.
    assert [c.content for c in chunks] == ["Overall materiality text.", "Performance materiality text."]


# Rule 5 (breadcrumb): the heading stack goes up and down correctly.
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


# Rule 5 (two texts): the header goes into the vector, not into the citation text.
def test_embed_text_carries_breadcrumb_but_content_does_not():
    doc = make_doc(
        Element(kind=H, text="3 Materiality", page=1, level=1),
        Element(kind=P, text="The threshold is 5%.", page=1),
    )
    chunk = chunk_document(doc)[0]
    assert chunk.content == "The threshold is 5%."
    assert chunk.embed_text.startswith("Manual > 3 Materiality")


# Rules 3 and 4: long sections are split within budget, with overlap between parts.
def test_long_section_is_split_within_budget_with_overlap():
    # 20 paragraphs of 5 sentences each: far more than 120 tokens.
    paragraphs = [Element(kind=P, text=" ".join(sentence(i) for i in range(n, n + 5)), page=1) for n in range(0, 100, 5)]
    doc = make_doc(Element(kind=H, text="4 Evidence", page=1, level=1), *paragraphs)
    chunks = chunk_document(doc, max_tokens=120, overlap_tokens=20)

    assert len(chunks) > 1
    assert all(c.token_count <= 120 + 5 for c in chunks)  # small slack: joining adds separators
    # Overlap: the first piece of chunk N+1 is text copied from the end of chunk N.
    # zip(chunks, chunks[1:]) walks consecutive pairs: (0,1), (1,2), (2,3)...
    for prev, nxt in zip(chunks, chunks[1:]):
        assert nxt.content.split("\n\n")[0] in prev.content


# Regression test for a real bug found while writing the chunker: leftover
# overlap right before a heading was emitted as a duplicate chunk.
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


# Rule 2: a table is its own chunk, and the paragraphs around it are separate.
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
    assert chunks[1].content == table  # unchanged, character for character


# Rule 2 (exception): a huge table is split by rows, each part keeping the header.
def test_huge_table_is_split_by_rows_with_header_repeated():
    rows = "\n".join(f"| Item {i} | {i * 1000} |" for i in range(200))
    table = f"| Item | Amount |\n| --- | --- |\n{rows}"
    parts = split_table(table, max_tokens=150)
    assert len(parts) > 1
    assert all(p.startswith("| Item | Amount |\n| --- | --- |") for p in parts)
    assert all(count_tokens(p) <= 150 for p in parts)


# Citations: a chunk spanning a page break records both pages.
def test_pages_are_recorded_across_page_breaks():
    doc = make_doc(
        Element(kind=H, text="4 Evidence", page=6, level=1),
        Element(kind=P, text="Starts on page six.", page=6),
        Element(kind=P, text="Continues on page seven.", page=7),
    )
    chunk = chunk_document(doc)[0]
    assert (chunk.page_start, chunk.page_end) == (6, 7)


# Idempotency: same input -> same ids, so re-indexing overwrites instead of duplicating.
def test_chunk_ids_are_deterministic():
    doc = make_doc(Element(kind=H, text="1 Intro", page=1, level=1), Element(kind=P, text="Hello.", page=1))
    assert [c.id for c in chunk_document(doc)] == [c.id for c in chunk_document(doc)] == ["manual-0000"]


# Edge case: text with no sentence punctuation at all still gets split.
def test_one_giant_sentence_is_split_by_words():
    giant = " ".join(["word"] * 1000)  # no punctuation at all, like some legal clauses
    parts = split_long_text(giant, max_tokens=100)
    assert len(parts) > 1 and all(count_tokens(p) <= 100 for p in parts)


# Bad configuration fails fast with a clear error instead of misbehaving.
def test_overlap_must_be_smaller_than_chunk():
    # pytest.raises passes only if the code inside raises that exception type.
    with pytest.raises(ValueError):
        chunk_document(make_doc(Element(kind=P, text="x", page=1)), max_tokens=50, overlap_tokens=50)
