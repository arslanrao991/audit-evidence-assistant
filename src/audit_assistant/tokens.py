"""Token counting.

Models read tokens, not characters. Chunk sizes, context limits and cost are
all measured in tokens, so we count them with the same tokenizer the embedding
model uses. OpenAI's text-embedding-3-* models use the `cl100k_base` encoding.

Rule of thumb for English: 1 token ≈ 4 characters ≈ 0.75 words. Legal text
with section numbers and abbreviations usually uses a few more tokens per word.
"""

from __future__ import annotations

from functools import lru_cache

# tiktoken is OpenAI's tokenizer library. It runs locally: no API call, no cost.
# The first call downloads the encoding file (~1.7 MB) and caches it on disk.
import tiktoken

# If you switch embedding model, check which encoding it uses and change this.
# (Chat models like gpt-4.1 use "o200k_base"; that matters for prompt-size
# limits, but chunk sizes are about the embedding model, so we use cl100k_base.)
EMBEDDING_ENCODING = "cl100k_base"


# lru_cache(maxsize=1) runs this function once and then returns the same
# object forever. Loading an encoder is slow; using it is fast. This is a
# simple way to make a lazily-created singleton in Python.
@lru_cache(maxsize=1)
def _encoder() -> tiktoken.Encoding:
    return tiktoken.get_encoding(EMBEDDING_ENCODING)


def count_tokens(text: str) -> int:
    # encode() turns text into a list of token ids (integers); its length is the token count.
    return len(_encoder().encode(text))


def tail_tokens(text: str, n: int) -> str:
    """Return roughly the last n tokens of text, cut at a word boundary (used for overlap)."""
    if n <= 0:
        return ""
    ids = _encoder().encode(text)
    if len(ids) <= n:
        return text  # the whole text is shorter than the overlap: return all of it
    # Take the last n token ids and turn them back into text.
    tail = _encoder().decode(ids[-n:])
    # A token boundary can fall in the middle of a word ("materi|ality"), so
    # drop everything up to the first space. Only do it if that space is near
    # the start (< 20 chars); otherwise we'd throw away too much text.
    space = tail.find(" ")
    return tail[space + 1 :] if 0 <= space < 20 else tail
