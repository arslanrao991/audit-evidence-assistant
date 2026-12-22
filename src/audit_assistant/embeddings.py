"""Text -> numbers, and how to compare those numbers.

Two functions the rest of the project uses:

    embed(texts)             list of texts -> list of vectors (calls Azure)
    cosine_similarity(a, b)  two vectors   -> one score (plain maths, no Azure)
"""

from __future__ import annotations

import math
import os
from functools import lru_cache

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import AzureOpenAI


@lru_cache(maxsize=1)  # sign in once, then reuse the same client
def _client() -> AzureOpenAI:
    """Parts 1-3 of step 2.1: read settings, sign in, connect."""
    load_dotenv()
    get_pass = get_bearer_token_provider(
        DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
    )
    return AzureOpenAI(
        azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
        api_version=os.environ["AZURE_OPENAI_API_VERSION"],
        azure_ad_token_provider=get_pass,
    )


def embed(texts: list[str]) -> list[list[float]]:
    """Part 4 of step 2.1, for many texts in one call. Vectors come back in the same order."""
    client = _client()  # first, because this is what loads .env
    response = client.embeddings.create(
        model=os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"],
        input=texts,
    )
    return [item.embedding for item in response.data]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """How closely two vectors point the same way: 1 = same direction, 0 = unrelated."""
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    length_a = math.sqrt(sum(x * x for x in a))
    length_b = math.sqrt(sum(y * y for y in b))
    return dot / (length_a * length_b)
