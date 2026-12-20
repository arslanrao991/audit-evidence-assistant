"""Data contracts for the pipeline.

Think of these like table schemas in a data warehouse: every stage reads one
shape and writes the next, so stages can be swapped (local PDF reader today,
Azure Document Intelligence in Lesson 2) without touching the rest.

    PDF ──extract──▶ ExtractedDocument (list of Elements) ──chunk──▶ list[Chunk]
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class ElementKind(str, Enum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    TABLE = "table"


class Element(BaseModel):
    """One structural block of a document, in reading order."""

    kind: ElementKind
    text: str
    page: int = Field(ge=1, description="1-based page number where the block starts")
    level: int = Field(
        default=0,
        description="Heading depth: 1 = chapter/part, 2 = section, 3 = sub-section. 0 for non-headings.",
    )


class ExtractedDocument(BaseModel):
    """Output of an extractor: the document as an ordered list of blocks."""

    doc_id: str = Field(description="Stable, URL-safe id derived from the file name")
    title: str
    source_file: str
    page_count: int
    elements: list[Element]
    extractor: str = Field(description="Which extractor produced this, for lineage")


class Chunk(BaseModel):
    """The unit we embed, index and cite.

    Everything an auditor would ask about an answer ("where did this come
    from?") must be answerable from these fields alone.
    """

    id: str = Field(description="Deterministic key: re-ingesting the same file overwrites, never duplicates")
    doc_id: str
    title: str
    source_file: str
    section_path: list[str] = Field(description="Heading breadcrumb, e.g. ['Part 3 Materiality', '3.2 Performance materiality']")
    page_start: int
    page_end: int
    content_type: ElementKind = Field(description="paragraph for prose, table for a whole table")
    content: str = Field(description="The raw text shown to the LLM and quoted in citations")
    embed_text: str = Field(description="What we embed: breadcrumb header + content")
    token_count: int
    access_groups: list[str] = Field(
        default_factory=lambda: ["all-staff"],
        description="Who may see this chunk. Used for security trimming in Lesson 8.",
    )
