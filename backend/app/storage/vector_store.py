"""Pluggable local embedding backends (FastEmbed ONNX + deterministic hash fallback)."""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Protocol

import numpy as np

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    """Interface for dense text embedding models."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        """Return L2-normalized float32 matrix of shape (len(texts), dimension)."""
        ...

    def embed_query(self, text: str) -> np.ndarray:
        """Return L2-normalized float32 vector of shape (dimension,)."""
        ...


def _l2_normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms = np.where(norms == 0.0, 1.0, norms)
    return (vectors / norms).astype(np.float32)


class HashEmbedder:
    """Deterministic, zero-download local embedder for offline tests and fallback.

    Uses signed feature hashing over lowercase word unigrams, bigrams, and
    character 3-grams so lexical & morphological similarity maps cleanly into
    a fixed-dimension L2-normalized float32 space.
    """

    def __init__(self, dimension: int = 384) -> None:
        self._dimension = dimension
        self._model_name = f"verity-hash-{dimension}"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def _encode_one(self, text: str) -> np.ndarray:
        vec = np.zeros(self._dimension, dtype=np.float32)
        tokens = _TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec

        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 2.0))
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"c:{tok[i:i+3]}", 0.5))
        for i in range(len(tokens) - 1):
            features.append((f"b:{tokens[i]}_{tokens[i+1]}", 1.5))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            val = int.from_bytes(digest, "little")
            idx = val % self._dimension
            sign = 1.0 if ((val >> 32) & 1) == 0 else -1.0
            vec[idx] += sign * weight

        return vec

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._dimension), dtype=np.float32)
        mat = np.stack([self._encode_one(t) for t in texts], axis=0)
        return _l2_normalize(mat)

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_documents([text])[0]


class FastEmbedder:
    """Local ONNX dense embedder via fastembed (e.g., BAAI/bge-small-en-v1.5)."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        from fastembed import TextEmbedding  # type: ignore

        self._model_name = model_name
        self._model = TextEmbedding(model_name=model_name)
        probe = list(self._model.embed(["probe"]))[0]
        self._dimension = int(len(probe))

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._dimension), dtype=np.float32)
        raw = np.asarray(list(self._model.embed(texts)), dtype=np.float32)
        return _l2_normalize(raw)

    def embed_query(self, text: str) -> np.ndarray:
        # BGE models benefit from query prefix when available
        query_text = (
            f"Represent this sentence for searching relevant passages: {text}"
            if "bge-" in self._model_name.lower()
            else text
        )
        return self.embed_documents([query_text])[0]


def build_embedder(backend: str = "auto", model_name: str = "BAAI/bge-small-en-v1.5") -> Embedder:
    """Instantiate configured embedding backend."""
    normalized = backend.strip().lower()
    if normalized == "hash":
        return HashEmbedder()
    if normalized == "fastembed":
        return FastEmbedder(model_name=model_name)
    if normalized == "auto":
        try:
            return FastEmbedder(model_name=model_name)
        except Exception as exc:
            logger.warning(
                "FastEmbed unavailable (%s); falling back to deterministic HashEmbedder.",
                exc,
            )
            return HashEmbedder()
    raise ValueError(f"Unknown embedding backend '{backend}'. Use 'auto', 'fastembed', or 'hash'.")
