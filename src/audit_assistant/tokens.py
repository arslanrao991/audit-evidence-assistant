"""Token counting.

Models read tokens, not characters. Chunk sizes, context limits and cost are
all measured in tokens, so we count them with the same tokenizer the embedding
model uses. OpenAI's text-embedding-3-* models use the `cl100k_base` encoding.
"""

from __future__ import annotations

from functools import lru_cache

import tiktoken

EMBEDDING_ENCODING = "cl100k_base"


@lru_cache(maxsize=1)
def _encoder() -> tiktoken.Encoding:
    return tiktoken.get_encoding(EMBEDDING_ENCODING)


def count_tokens(text: str) -> int:
    return len(_encoder().encode(text))


def tail_tokens(text: str, n: int) -> str:
    """Return roughly the last n tokens of text, cut at a word boundary (used for overlap)."""
    if n <= 0:
        return ""
    ids = _encoder().encode(text)
    if len(ids) <= n:
        return text
    tail = _encoder().decode(ids[-n:])
    # Drop the first partial word so the overlap starts cleanly.
    space = tail.find(" ")
    return tail[space + 1 :] if 0 <= space < 20 else tail
