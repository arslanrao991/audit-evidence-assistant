"""Structure-aware chunking.

Rules, in priority order:

1. Never mix sections. A heading always closes the current chunk, so one chunk
   never straddles "3.2 Performance materiality" and "3.3 Clearly trivial".
2. Keep tables whole. A table split in half loses its header row and becomes
   meaningless numbers. Only very large tables are split, by rows, with the
   header repeated on every part.
3. Respect a token budget. Paragraphs in a section are packed together until
   `max_tokens`; an oversized paragraph is split at sentence boundaries.
4. Overlap only inside a section. When a section is too long and must be cut,
   the next chunk starts with the tail of the previous one so a sentence that
   depends on the one before it still makes sense. No overlap across headings.
5. Carry context. Each chunk stores its heading breadcrumb, and the text we
   embed starts with "title > section > sub-section", so a chunk that only
   says "the threshold is 5%" is still findable by "materiality threshold".

How the main loop works, in one picture:

    elements:  [H 3 Materiality] [P ...] [H 3.1 Overall] [P ...] [T table] [P ...]
                      │             │           │           │        │        │
    action:     flush + push     add to      flush +     add to   flush +  add to
                heading          buffer      push        buffer   emit     buffer
                                             heading               table
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from audit_assistant.models import Chunk, ElementKind, ExtractedDocument
from audit_assistant.tokens import count_tokens, tail_tokens

# Split between sentences: after . ! ? or ; followed by whitespace, but only if
# the next sentence starts with a capital, digit, bracket or quote.
#   (?<=[.!?;])  "lookbehind": the previous char is punctuation (kept in the sentence)
#   \s+          the whitespace we split on (removed)
#   (?=[A-Z0-9(\"'])  "lookahead": next char starts a new sentence (kept)
# The lookahead avoids splitting "e.g. the auditor" (lower-case after the dot).
SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9(\"'])")


# @dataclass writes __init__, __repr__ and __eq__ for us from the field list.
# We use plain dataclasses (not Pydantic) for these internal helpers because
# they never leave this module, so they don't need validation.
# The leading underscore means "private to this module".
@dataclass
class _Piece:
    """A piece of text waiting in the buffer, with the page it came from."""

    text: str
    page: int


@dataclass
class _Buffer:
    """The chunk currently being built: pieces of text plus a running token total."""

    # field(default_factory=list) gives each _Buffer its own new list
    # (same mutable-default trap as explained in models.py).
    pieces: list[_Piece] = field(default_factory=list)
    tokens: int = 0
    # True while the buffer holds nothing but the overlap copied from the previous
    # chunk. If a heading arrives at that moment, we must NOT emit it: it would be
    # a chunk that only repeats the end of the previous chunk (the bug the test
    # `test_no_overlap_only_chunk_at_section_end` guards against).
    overlap_only: bool = False

    def add(self, text: str, page: int, tokens: int, is_overlap: bool = False) -> None:
        self.pieces.append(_Piece(text, page))
        self.tokens += tokens
        # Only "overlap only" if this overlap piece is the sole thing in the buffer.
        # As soon as real text is added, this becomes False.
        self.overlap_only = is_overlap and len(self.pieces) == 1

    def clear(self) -> None:
        self.pieces.clear()
        self.tokens = 0
        self.overlap_only = False


def split_long_text(text: str, max_tokens: int) -> list[str]:
    """Split text that exceeds max_tokens at sentence boundaries, falling back to words.

    Greedy packing: keep adding sentences to `current` until the next one would
    go over budget, then start a new part.
    """
    if count_tokens(text) <= max_tokens:
        return [text]  # fast path: most paragraphs fit
    parts: list[str] = []
    current = ""
    for sentence in SENTENCE_SPLIT.split(text):
        # Try adding this sentence to the part we're building.
        candidate = f"{current} {sentence}".strip()
        if count_tokens(candidate) <= max_tokens:
            current = candidate
            continue
        # It doesn't fit: close the current part (if any)...
        if current:
            parts.append(current)
        # ...and start the next part with this sentence.
        if count_tokens(sentence) <= max_tokens:
            current = sentence
        else:
            # One enormous "sentence" that alone exceeds the budget. Common in
            # legal text: a clause can run for half a page with only semicolons
            # and commas. Last resort: pack it word by word.
            words, current = sentence.split(), ""
            for word in words:
                candidate = f"{current} {word}".strip()
                if count_tokens(candidate) > max_tokens and current:
                    parts.append(current)
                    current = word
                else:
                    current = candidate
    if current:
        parts.append(current)  # the last part
    return parts


def split_table(markdown: str, max_tokens: int) -> list[str]:
    """Split a Markdown table by rows, repeating the header (and separator) row on each part.

    Input looks like:
        | Benchmark | Range |        <- header row
        | --- | --- |                <- separator row (Markdown syntax)
        | Profit before tax | 5% |   <- data rows...
    Every output part starts with the header + separator, so each part is a
    valid, readable table on its own.
    """
    lines = [ln for ln in markdown.splitlines() if ln.strip()]
    # Leave it alone if it fits, or if it is too short to split meaningfully
    # (header + separator + at least 2 rows = 4 lines).
    if count_tokens(markdown) <= max_tokens or len(lines) < 4:
        return [markdown]
    # Is line 2 a separator like "| --- | :---: |"? If so, it belongs to the header.
    has_separator = bool(re.match(r"^\|?\s*:?-{3,}", lines[1]))
    header = lines[:2] if has_separator else lines[:1]
    rows = lines[len(header) :]
    header_tokens = count_tokens("\n".join(header))
    # Every part pays for the header, so start each part's count at header_tokens.
    parts, current, current_tokens = [], [], header_tokens
    for row in rows:
        row_tokens = count_tokens(row) + 1  # +1 for the newline that joins rows
        if current and current_tokens + row_tokens > max_tokens:
            parts.append("\n".join(header + current))  # close this part
            current, current_tokens = [], header_tokens  # start the next one
        current.append(row)
        current_tokens += row_tokens
    if current:
        parts.append("\n".join(header + current))
    return parts


def chunk_document(
    doc: ExtractedDocument,
    max_tokens: int = 500,
    overlap_tokens: int = 60,
    table_max_tokens: int | None = None,
) -> list[Chunk]:
    """Turn an ExtractedDocument into Chunks, following the five rules above."""
    # Fail fast on a nonsense configuration: with overlap >= size, every chunk
    # would be mostly repeated text and the loop could never make progress.
    if overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be smaller than max_tokens")
    # Tables get double the budget by default: splitting hurts them most.
    table_max_tokens = table_max_tokens or max_tokens * 2

    chunks: list[Chunk] = []
    # The heading stack. For "3 Materiality" then "3.2 Performance materiality"
    # it holds [(1, "3 Materiality"), (2, "3.2 Performance materiality")].
    section: list[tuple[int, str]] = []
    buf = _Buffer()

    # --- nested helpers: they share `chunks`, `section` and `buf` above ------

    def section_path() -> list[str]:
        # Just the heading texts from the stack, e.g. ["3 Materiality", "3.2 ..."].
        return [text for _, text in section]

    def emit(content: str, page_start: int, page_end: int, kind: ElementKind) -> None:
        """Create one Chunk and append it to the output list."""
        path = section_path()
        # Breadcrumb header for embedding, e.g. "Manual > 3 Materiality > 3.2 ..."
        # ([doc.title, *path] means: a list with title first, then every item of path.)
        header = " > ".join([doc.title, *path])
        chunks.append(
            Chunk(
                # len(chunks) is this chunk's position: 0, 1, 2... formatted as
                # 4 digits ("0007") so ids sort correctly as text.
                id=f"{doc.doc_id}-{len(chunks):04d}",
                doc_id=doc.doc_id,
                title=doc.title,
                source_file=doc.source_file,
                section_path=path,
                page_start=page_start,
                page_end=page_end,
                content_type=kind,
                content=content,
                embed_text=f"{header}\n\n{content}",
                token_count=count_tokens(content),
            )
        )

    def flush(carry_overlap: bool = False) -> None:
        """Turn the buffer into a chunk and empty it.

        carry_overlap=True is used when we cut a long section in the middle:
        the tail of this chunk is copied into the (now empty) buffer so the next
        chunk starts with some context. carry_overlap=False is used at headings
        and tables: a new section starts clean.
        """
        if not buf.pieces:
            return  # nothing to emit
        if buf.overlap_only:
            # The buffer only holds leftover overlap from the previous chunk
            # (we were cut right before a heading). Emitting it would create a
            # duplicate, so throw it away instead.
            buf.clear()
            return
        # Paragraphs inside one chunk are separated by a blank line.
        content = "\n\n".join(p.text for p in buf.pieces)
        last_page = buf.pieces[-1].page
        emit(content, buf.pieces[0].page, last_page, ElementKind.PARAGRAPH)
        buf.clear()
        if carry_overlap and overlap_tokens:
            tail = tail_tokens(content, overlap_tokens)
            buf.add(tail, last_page, count_tokens(tail), is_overlap=True)

    # --- main loop: walk the document's elements in reading order ------------

    for el in doc.elements:
        # `is` compares identity; enum members are singletons, so `is` is the
        # idiomatic (and fastest) way to compare them.
        if el.kind is ElementKind.HEADING:
            # Rule 1: a heading closes whatever we were building (no overlap).
            flush()
            # Update the heading stack. Pop every heading at the same level or
            # deeper: a new "3.3" replaces "3.2" (same level) and any "3.2.1"
            # under it, while a new "4" clears "3" and everything below.
            while section and section[-1][0] >= el.level:
                section.pop()
            section.append((el.level, el.text))
            # Note: the heading text itself is NOT added to the chunk content;
            # it lives in section_path and in embed_text instead.

        elif el.kind is ElementKind.TABLE:
            # Rule 2: tables are their own chunk(s), never mixed with prose.
            flush()
            for part in split_table(el.text, table_max_tokens):
                emit(part, el.page, el.page, ElementKind.TABLE)

        else:  # paragraph
            # Rule 3: split oversized paragraphs. The budget is reduced by the
            # overlap so a piece still fits after the overlap is prepended.
            for piece in split_long_text(el.text, max_tokens - overlap_tokens):
                tokens = count_tokens(piece)
                # Would this piece push the chunk over budget? Then close the
                # chunk first (Rule 4: with overlap, since we're mid-section).
                # `and buf.pieces` stops us emitting an empty chunk.
                if buf.tokens + tokens > max_tokens and buf.pieces:
                    flush(carry_overlap=True)
                buf.add(piece, el.page, tokens)

    flush()  # emit whatever is left at the end of the document
    return chunks
