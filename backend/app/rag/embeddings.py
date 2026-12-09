"""Embeddings client (M14) — local endpoint with deterministic fallback.

Primary: local embedding endpoint (:1231, nomic-embed-text, 768-d).
Fallback: deterministic hashed embedding (feature-hash → 768-d vector)
when the model is unreachable, flagged fallback_embedding=true (spec Part I).
"""

from __future__ import annotations

import hashlib
import logging
import math
import re

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 768


async def embed_text(text: str) -> tuple[list[float], bool]:
    """
    Embed text via the local endpoint.

    Returns (vector, fallback_used).
    On any failure → deterministic hashed embedding (fallback_used=True).
    """
    settings = get_settings()
    base_url = settings.embedding_base_url

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                f"{base_url}/embeddings",
                json={
                    "model": "nomic-embed-text",
                    "input": text,
                },
            )
            response.raise_for_status()
            data = response.json()
            vector = data["data"][0]["embedding"]

            if len(vector) != EMBEDDING_DIM:
                raise ValueError(f"Expected {EMBEDDING_DIM}-d vector, got {len(vector)}")

            return [float(x) for x in vector], False

    except Exception as e:
        logger.warning("Embedding endpoint unreachable (%s) — using fallback", e)
        return hashed_embedding(text), True


def hashed_embedding(text: str) -> list[float]:
    """
    Deterministic hashed embedding (fallback when model unreachable).

    Feature-hash: tokenize → hash each token → accumulate into a 768-d
    vector → L2-normalise. Deterministic: same text → same vector.
    NOT semantically meaningful, but keeps the system functional offline
    and is flagged fallback_embedding=true.
    """
    vector = [0.0] * EMBEDDING_DIM

    # Tokenize: lowercase words + character trigrams
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    # Add character trigrams for partial matching
    clean = re.sub(r"[^a-z0-9 ]", "", text.lower())
    trigrams = [clean[i : i + 3] for i in range(len(clean) - 2)]

    for token in tokens + trigrams:
        # Hash token to a bucket + sign
        h = hashlib.sha256(token.encode()).digest()
        bucket = int.from_bytes(h[:4], "big") % EMBEDDING_DIM
        sign = 1.0 if h[4] % 2 == 0 else -1.0
        vector[bucket] += sign

    # L2 normalise
    norm = math.sqrt(sum(x * x for x in vector))
    if norm > 0:
        vector = [x / norm for x in vector]

    return vector
