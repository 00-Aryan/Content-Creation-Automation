"""Shared CPU ONNX and Deterministic Fallback Embedding Providers for Video RAG.

Provides a unified EmbeddingProvider protocol and implementations:
- FastEmbedProvider: CPU-only ONNX quantized BAAI/bge-small-en-v1.5 embedding engine.
- HashBagEmbeddingProvider: Zero-download deterministic offline fallback for tests.
- cosine_similarity: Pure mathematical cosine similarity helper with safe zero handling.
"""

import hashlib
import math
import re
from typing import Any, Protocol, Sequence, runtime_checkable


@runtime_checkable
class EmbeddingProvider(Protocol):
    """Protocol for embedding providers used in Video RAG chunking and indexing."""

    @property
    def dimension(self) -> int:
        """Embedding vector dimension."""
        ...

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed a sequence of text strings into float vectors."""
        ...


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity between two float vectors.

    Safely handles zero vectors and differing lengths by returning 0.0.
    Clamps the output strictly within [-1.0, 1.0].
    """
    if len(vec_a) != len(vec_b) or len(vec_a) == 0:
        return 0.0

    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a_sq = sum(a * a for a in vec_a)
    norm_b_sq = sum(b * b for b in vec_b)

    if norm_a_sq <= 1e-12 or norm_b_sq <= 1e-12:
        return 0.0

    denom = math.sqrt(norm_a_sq) * math.sqrt(norm_b_sq)
    cos = dot / denom
    return float(max(-1.0, min(1.0, cos)))


class FastEmbedProvider:
    """CPU-only ONNX embedding engine wrapping fastembed.TextEmbedding.

    Uses BAAI/bge-small-en-v1.5 (384-dimensional quantized ONNX).
    Fastembed is imported lazily inside _get_model() and cached per instance.
    """

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        self._model_name = model_name
        self._dimension = 384
        self._model: Any | None = None

    @property
    def dimension(self) -> int:
        return self._dimension

    def _get_model(self) -> Any:
        if self._model is None:
            try:
                import fastembed  # type: ignore[import-not-found]
            except ImportError as exc:
                raise RuntimeError(
                    "fastembed is not installed. Run: uv pip install fastembed"
                ) from exc
            self._model = fastembed.TextEmbedding(model_name=self._model_name)
        return self._model

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate 384-dim normalized float embeddings using fastembed."""
        if not texts:
            return []
        model = self._get_model()
        embeddings = model.embed(list(texts))
        return [[float(x) for x in vec] for vec in embeddings]


class HashBagEmbeddingProvider:
    """Lightweight deterministic offline fallback embedding provider.

    Maps word tokens to hash buckets with random sign projections and L2 normalization.
    Ensures tests and no-model offline environments compute real cosine similarity
    proportional to lexical and topic overlap with zero external downloads.
    """

    def __init__(self, dimension: int = 128) -> None:
        if dimension <= 0:
            raise ValueError("dimension must be strictly positive")
        self._dimension = dimension

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Deterministically map text strings to unit L2-norm float vectors."""
        results: list[list[float]] = []

        for text in texts:
            vec = [0.0] * self._dimension
            words = re.findall(r"\w+", text.lower())

            for w in words:
                digest = hashlib.md5(w.encode("utf-8")).digest()
                bucket = int.from_bytes(digest[:4], "big") % self._dimension
                sign = 1.0 if (digest[4] & 1) else -1.0
                vec[bucket] += sign

            norm_sq = sum(x * x for x in vec)
            if norm_sq > 1e-12:
                norm = math.sqrt(norm_sq)
                vec = [float(x / norm) for x in vec]
            else:
                vec = [0.0] * self._dimension

            results.append(vec)

        return results
