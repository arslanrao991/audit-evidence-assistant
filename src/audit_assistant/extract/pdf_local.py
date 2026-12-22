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
from collections import Counter  # a dict that counts things: Counter(["a","a","b"]) -> {"a": 2, "b": 1}
from pathlib import Path

from pypdf import PdfReader

from audit_assistant.models import Element, ElementKind, ExtractedDocument

# ---------------------------------------------------------------------------
# Heading detection rules
# ---------------------------------------------------------------------------
# A list of (compiled regex, heading level). Checked in order; first match wins.
# re.compile() builds the regex once at import time instead of on every line.
#
# Tune these per document family: tax law, ISA standards and firm manuals all
# number their sections differently. This is the weakest part of the local
# extractor, and the main thing Document Intelligence replaces.
HEADING_PATTERNS: list[tuple[re.Pattern[str], int]] = [
    # "PART III", "Chapter 4", "SCHEDULE 2 ..." -> top level.
    # \b is a word boundary so "PARTNERSHIP" does not match "PART".
    (re.compile(r"^(PART|CHAPTER|SCHEDULE)\s+[IVXLC\d]+\b.*$", re.IGNORECASE), 1),
    # "3 Materiality": a number, a space, a capital letter, then 2-80 chars with
    # NO full stop. The "no full stop" part stops ordinary sentences that happen
    # to start with a number ("5 copies were sent.") from looking like headings.
    (re.compile(r"^\d+\s+[A-Z][^.]{2,80}$"), 1),
    # "3.2 Performance materiality" -> level 2
    (re.compile(r"^\d+\.\d+\s+[A-Z][^.]{2,80}$"), 2),
    # "3.2.1 Clearly trivial" -> level 3
    (re.compile(r"^\d+\.\d+\.\d+\s+[A-Z][^.]{2,80}$"), 3),
]

# Lines that are only a page number: "7", "Page 7", "7 of 20", "page 7 of 20".
PAGE_NUMBER = re.compile(r"^(page\s+)?\d+(\s+of\s+\d+)?$", re.IGNORECASE)

# A line ending in sentence punctuation (or a closing bracket) may be the end of a paragraph.
SENTENCE_END = re.compile(r"[.:;?!)]$")


def slugify(name: str) -> str:
    """File name -> id that is safe as an Azure AI Search key (letters, digits, -, _).

    Example: "ISA 320 (Revised).pdf" -> "isa-320-revised-pdf"
    """
    # Replace every run of characters that is not a letter or digit with one "-",
    # then trim dashes from the ends and lower-case it.
    slug = re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-").lower()
    return slug or "doc"  # a name made only of symbols would give "", so fall back


def heading_level(line: str) -> int:
    """Return 1/2/3 if the line looks like a heading, else 0 (meaning 'not a heading')."""
    for pattern, level in HEADING_PATTERNS:
        if pattern.match(line):  # .match() anchors at the start of the string
            return level
    return 0


def find_repeated_lines(pages: list[list[str]], min_share: float = 0.5) -> set[str]:
    """Lines that appear on at least `min_share` of pages are headers/footers.

    Only meaningful with 3+ pages; on a 1-2 page document everything "repeats".
    """
    if len(pages) < 3:
        return set()
    # set(page) so a line that appears twice on ONE page is only counted once for
    # that page. We want "how many pages contain this line", not "how many times".
    counts = Counter(line for page in pages for line in set(page))
    # e.g. 10 pages * 0.5 = 5 pages. max(2, ...) keeps the bar at 2 pages or more.
    threshold = max(2, int(len(pages) * min_share))
    return {line for line, n in counts.items() if n >= threshold}


def elements_from_pages(pages_text: list[str]) -> list[Element]:
    """Turn raw per-page text into ordered heading/paragraph Elements.

    Kept separate from PDF reading so it can be unit-tested with plain strings:
    the tests never need a real PDF file.
    """
    # Split each page into lines, strip spaces, and drop empty lines.
    # Result: one list of lines per page.
    pages = [[ln.strip() for ln in text.splitlines() if ln.strip()] for text in pages_text]
    boilerplate = find_repeated_lines(pages)

    elements: list[Element] = []
    buffer: list[str] = []  # lines of the paragraph we are currently building
    buffer_page = 1         # page where that paragraph started (for citations)

    # A nested function ("closure"): it can read and change `buffer` and
    # `elements` from the enclosing function. Calling flush() means
    # "the current paragraph is finished; save it and start a new one".
    def flush() -> None:
        if buffer:
            # PDF lines are wrapped at the page width, so join them with spaces.
            elements.append(Element(kind=ElementKind.PARAGRAPH, text=" ".join(buffer), page=buffer_page))
            buffer.clear()

    # enumerate(..., start=1) gives page numbers starting from 1, as humans count.
    for page_no, lines in enumerate(pages, start=1):
        for line in lines:
            # Step 1: drop running headers/footers and bare page numbers.
            if line in boilerplate or PAGE_NUMBER.match(line):
                continue
            # Step 2: a heading closes the current paragraph and becomes its own element.
            level = heading_level(line)
            if level:
                flush()
                elements.append(Element(kind=ElementKind.HEADING, text=line, page=page_no, level=level))
                continue
            # Step 3: body text. Remember the page where a new paragraph starts.
            if not buffer:
                buffer_page = page_no
            buffer.append(line)
            # Heuristic for "end of paragraph": the line ends with punctuation AND
            # is shorter than a full line. A full-width line ending in "." is
            # probably just a sentence that happens to end at the margin, with
            # the paragraph continuing on the next line. 70 chars is roughly
            # a full line at a normal font size on A4/Letter.
            if SENTENCE_END.search(line) and len(line) < 70:
                flush()
    flush()  # don't forget the last paragraph of the document
    return elements


def extract_pdf(path: str | Path) -> ExtractedDocument:
    """Read a PDF from disk and return it as an ExtractedDocument."""
    path = Path(path)  # accept either a string or a Path
    reader = PdfReader(str(path))
    # extract_text() can return None for image-only (scanned) pages, so `or ""`.
    # A scanned PDF gives you empty pages here; Document Intelligence (OCR) fixes that.
    pages_text = [page.extract_text() or "" for page in reader.pages]
    # Prefer the title stored in the PDF's metadata; otherwise build one from the
    # file name: "sample_audit_manual" -> "Sample Audit Manual".
    meta_title = (reader.metadata.title if reader.metadata else None) or ""
    return ExtractedDocument(
        doc_id=slugify(path.stem),  # .stem is the file name without ".pdf"
        title=meta_title.strip() or path.stem.replace("_", " ").replace("-", " ").title(),
        source_file=path.name,
        page_count=len(reader.pages),
        elements=elements_from_pages(pages_text),
        extractor="pypdf-local",  # lineage: which extractor produced these elements
    )
