"""Data contracts for the pipeline.

Think of these like table schemas in a data warehouse: every stage reads one
shape and writes the next, so stages can be swapped (local PDF reader today,
Azure Document Intelligence in Lesson 2) without touching the rest.

    PDF ──extract──▶ ExtractedDocument (list of Elements) ──chunk──▶ list[Chunk]
"""

# Lets type hints refer to classes defined later in the file and keeps hints
# as plain strings at runtime (slightly faster imports). Standard in modern code.
from __future__ import annotations

from enum import Enum

# Pydantic validates data against these classes. If a stage produces a chunk
# with page_start="three", it fails loudly here instead of silently corrupting
# the search index later. Same idea as schema enforcement on a silver table.
from pydantic import BaseModel, Field


class ElementKind(str, Enum):
    """The three kinds of block we care about.

    Inheriting from `str` as well as `Enum` means each value *is* a string, so
    it serialises to JSON as "heading" (not "ElementKind.HEADING") and can be
    compared with plain strings: `ElementKind.HEADING == "heading"` is True.
    """

    HEADING = "heading"      # a section title: drives chunk boundaries
    PARAGRAPH = "paragraph"  # body text: packed into chunks
    TABLE = "table"          # a whole table as Markdown: kept as its own chunk


class Element(BaseModel):
    """One structural block of a document, in reading order."""

    kind: ElementKind
    text: str
    # Field(...) adds validation rules and documentation. `ge=1` means
    # "greater than or equal to 1": page 0 would raise a ValidationError.
    page: int = Field(ge=1, description="1-based page number where the block starts")
    level: int = Field(
        default=0,
        description="Heading depth: 1 = chapter/part, 2 = section, 3 = sub-section. 0 for non-headings.",
    )


class ExtractedDocument(BaseModel):
    """Output of an extractor: the document as an ordered list of blocks.

    This is the *bronze* layer: close to the source, structure recovered,
    nothing thrown away yet except headers/footers.
    """

    doc_id: str = Field(description="Stable, URL-safe id derived from the file name")
    title: str
    source_file: str  # kept for lineage: every chunk can be traced back to its file
    page_count: int
    elements: list[Element]
    extractor: str = Field(description="Which extractor produced this, for lineage")


class Chunk(BaseModel):
    """The unit we embed, index and cite.

    This is the *silver* layer. Everything an auditor would ask about an
    answer ("where did this come from?") must be answerable from these fields.
    In Lesson 3 each field becomes a field in the Azure AI Search index.
    """

    # Deterministic id: the same file always produces the same ids, so loading
    # it twice overwrites instead of duplicating (an idempotent load).
    id: str = Field(description="Deterministic key: re-ingesting the same file overwrites, never duplicates")
    doc_id: str  # lets us delete/replace all chunks of one document as a unit
    title: str
    source_file: str
    section_path: list[str] = Field(description="Heading breadcrumb, e.g. ['Part 3 Materiality', '3.2 Performance materiality']")
    page_start: int  # page-level citations: what an auditor actually checks
    page_end: int
    content_type: ElementKind = Field(description="paragraph for prose, table for a whole table")
    # Two versions of the text, on purpose:
    #   content    -> shown to the LLM and quoted back in citations (clean, no added header)
    #   embed_text -> turned into the vector (header + content, so the vector
    #                 "knows" which section the text belongs to)
    content: str = Field(description="The raw text shown to the LLM and quoted in citations")
    embed_text: str = Field(description="What we embed: breadcrumb header + content")
    token_count: int  # for cost estimates and spotting chunk-size drift in monitoring
    # `default_factory` builds a NEW list for every chunk. Writing
    # `= ["all-staff"]` directly would make every chunk share one list object,
    # a classic Python bug (mutable default argument).
    access_groups: list[str] = Field(
        default_factory=lambda: ["all-staff"],
        description="Who may see this chunk. Used for security trimming in Lesson 8.",
    )
