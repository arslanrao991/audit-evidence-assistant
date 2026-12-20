"""Local PDF extractor (no Azure needed).

pypdf only gives us raw text lines per page. It knows nothing about headings,
paragraphs or tables, so we rebuild that structure with heuristics:

1. Remove running headers/footers (lines that repeat on most pages) and bare
   page numbers.
2. Classify each remaining line as a heading (by regex patterns) or body text.
3. Glue body lines back into paragraphs.

This works for simple, born-digital PDFs and is good enough to learn chunking.
It fails on scans, multi-column layouts and tables, which is exactly why
Lesson 2 swaps in Azure Document Intelligence behind the same interface.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from pypdf import PdfReader

from audit_assistant.models import Element, ElementKind, ExtractedDocument

# (pattern, heading level). Checked in order; first match wins.
# Tune these per document family: tax law, ISA standards and firm manuals all
# number their sections differently.
HEADING_PATTERNS: list[tuple[re.Pattern[str], int]] = [
    (re.compile(r"^(PART|CHAPTER|SCHEDULE)\s+[IVXLC\d]+\b.*$", re.IGNORECASE), 1),
    (re.compile(r"^\d+\s+[A-Z][^.]{2,80}$"), 1),  # "3 Materiality"
    (re.compile(r"^\d+\.\d+\s+[A-Z][^.]{2,80}$"), 2),  # "3.2 Performance materiality"
    (re.compile(r"^\d+\.\d+\.\d+\s+[A-Z][^.]{2,80}$"), 3),  # "3.2.1 Clearly trivial"
]

PAGE_NUMBER = re.compile(r"^(page\s+)?\d+(\s+of\s+\d+)?$", re.IGNORECASE)
SENTENCE_END = re.compile(r"[.:;?!)]$")


def slugify(name: str) -> str:
    """File name -> id that is safe as an Azure AI Search key (letters, digits, -, _)."""
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    return slug or "doc"


def heading_level(line: str) -> int:
    for pattern, level in HEADING_PATTERNS:
        if pattern.match(line):
            return level
    return 0


def find_repeated_lines(pages: list[list[str]], min_share: float = 0.5) -> set[str]:
    """Lines that appear on at least `min_share` of pages are headers/footers.

    Only meaningful with 3+ pages; on a 1-2 page document everything "repeats".
    """
    if len(pages) < 3:
        return set()
    counts = Counter(line for page in pages for line in set(page))
    threshold = max(2, int(len(pages) * min_share))
    return {line for line, n in counts.items() if n >= threshold}


def elements_from_pages(pages_text: list[str]) -> list[Element]:
    """Turn raw per-page text into ordered heading/paragraph Elements.

    Kept separate from PDF reading so it can be unit-tested with plain strings.
    """
    pages = [[ln.strip() for ln in text.splitlines() if ln.strip()] for text in pages_text]
    boilerplate = find_repeated_lines(pages)

    elements: list[Element] = []
    buffer: list[str] = []
    buffer_page = 1

    def flush() -> None:
        if buffer:
            elements.append(Element(kind=ElementKind.PARAGRAPH, text=" ".join(buffer), page=buffer_page))
            buffer.clear()

    for page_no, lines in enumerate(pages, start=1):
        for line in lines:
            if line in boilerplate or PAGE_NUMBER.match(line):
                continue
            level = heading_level(line)
            if level:
                flush()
                elements.append(Element(kind=ElementKind.HEADING, text=line, page=page_no, level=level))
                continue
            if not buffer:
                buffer_page = page_no
            buffer.append(line)
            # A line ending in punctuation that is clearly shorter than a full
            # line is probably the last line of a paragraph.
            if SENTENCE_END.search(line) and len(line) < 70:
                flush()
    flush()
    return elements


def extract_pdf(path: str | Path) -> ExtractedDocument:
    path = Path(path)
    reader = PdfReader(str(path))
    pages_text = [page.extract_text() or "" for page in reader.pages]
    meta_title = (reader.metadata.title if reader.metadata else None) or ""
    return ExtractedDocument(
        doc_id=slugify(path.stem),
        title=meta_title.strip() or path.stem.replace("_", " ").replace("-", " ").title(),
        source_file=path.name,
        page_count=len(reader.pages),
        elements=elements_from_pages(pages_text),
        extractor="pypdf-local",
    )
