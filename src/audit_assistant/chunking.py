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
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from audit_assistant.models import Chunk, ElementKind, ExtractedDocument
from audit_assistant.tokens import count_tokens, tail_tokens

SENTENCE_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z0-9(\"'])")


@dataclass
class _Piece:
    text: str
    page: int


@dataclass
class _Buffer:
    pieces: list[_Piece] = field(default_factory=list)
    tokens: int = 0
    overlap_only: bool = False  # True while the buffer holds nothing but carried-over overlap

    def add(self, text: str, page: int, tokens: int, is_overlap: bool = False) -> None:
        self.pieces.append(_Piece(text, page))
        self.tokens += tokens
        self.overlap_only = is_overlap and len(self.pieces) == 1

    def clear(self) -> None:
        self.pieces.clear()
        self.tokens = 0
        self.overlap_only = False


def split_long_text(text: str, max_tokens: int) -> list[str]:
    """Split text that exceeds max_tokens at sentence boundaries, falling back to words."""
    if count_tokens(text) <= max_tokens:
        return [text]
    parts: list[str] = []
    current = ""
    for sentence in SENTENCE_SPLIT.split(text):
        candidate = f"{current} {sentence}".strip()
        if count_tokens(candidate) <= max_tokens:
            current = candidate
            continue
        if current:
            parts.append(current)
        if count_tokens(sentence) <= max_tokens:
            current = sentence
        else:  # one enormous "sentence" (common in legal text): cut by words
            words, current = sentence.split(), ""
            for word in words:
                candidate = f"{current} {word}".strip()
                if count_tokens(candidate) > max_tokens and current:
                    parts.append(current)
                    current = word
                else:
                    current = candidate
    if current:
        parts.append(current)
    return parts


def split_table(markdown: str, max_tokens: int) -> list[str]:
    """Split a Markdown table by rows, repeating the header (and separator) row on each part."""
    lines = [ln for ln in markdown.splitlines() if ln.strip()]
    if count_tokens(markdown) <= max_tokens or len(lines) < 4:
        return [markdown]
    has_separator = bool(re.match(r"^\|?\s*:?-{3,}", lines[1]))
    header = lines[:2] if has_separator else lines[:1]
    rows = lines[len(header) :]
    header_tokens = count_tokens("\n".join(header))
    parts, current, current_tokens = [], [], header_tokens
    for row in rows:
        row_tokens = count_tokens(row) + 1
        if current and current_tokens + row_tokens > max_tokens:
            parts.append("\n".join(header + current))
            current, current_tokens = [], header_tokens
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
    if overlap_tokens >= max_tokens:
        raise ValueError("overlap_tokens must be smaller than max_tokens")
    table_max_tokens = table_max_tokens or max_tokens * 2  # tables get more room: splitting hurts them most

    chunks: list[Chunk] = []
    section: list[tuple[int, str]] = []  # stack of (level, heading text)
    buf = _Buffer()

    def section_path() -> list[str]:
        return [text for _, text in section]

    def emit(content: str, page_start: int, page_end: int, kind: ElementKind) -> None:
        path = section_path()
        header = " > ".join([doc.title, *path])
        chunks.append(
            Chunk(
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
        if not buf.pieces:
            return
        if buf.overlap_only:  # never emit a chunk that is only a repeat of the previous one
            buf.clear()
            return
        content = "\n\n".join(p.text for p in buf.pieces)
        last_page = buf.pieces[-1].page
        emit(content, buf.pieces[0].page, last_page, ElementKind.PARAGRAPH)
        buf.clear()
        if carry_overlap and overlap_tokens:
            tail = tail_tokens(content, overlap_tokens)
            buf.add(tail, last_page, count_tokens(tail), is_overlap=True)

    for el in doc.elements:
        if el.kind is ElementKind.HEADING:
            flush()
            while section and section[-1][0] >= el.level:
                section.pop()
            section.append((el.level, el.text))

        elif el.kind is ElementKind.TABLE:
            flush()
            for part in split_table(el.text, table_max_tokens):
                emit(part, el.page, el.page, ElementKind.TABLE)

        else:  # paragraph
            for piece in split_long_text(el.text, max_tokens - overlap_tokens):
                tokens = count_tokens(piece)
                if buf.tokens + tokens > max_tokens and buf.pieces:
                    flush(carry_overlap=True)
                buf.add(piece, el.page, tokens)

    flush()
    return chunks
