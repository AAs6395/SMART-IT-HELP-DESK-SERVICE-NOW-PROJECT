"""
rag/embeddings.py
-----------------
Embedding provider supporting SentenceTransformers (`all-MiniLM-L6-v2`) when installed
and cached, with a deterministic 384-dim feature-hashing + n-gram dense projection
fallback so semantic search and vector indexing run reliably offline as well.
"""

from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from typing import Sequence

import numpy as np

from backend.app.config import get_settings


class EmbeddingProvider:
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2", dim: int = 384) -> None:
        self.model_name = model_name
        self.dim = dim
        self._st_model = None
        self.backend_name = "deterministic-hashed-ngram-384"

        try:
            from sentence_transformers import SentenceTransformer

            self._st_model = SentenceTransformer(model_name, local_files_only=True)
            self.backend_name = "sentence-transformers"
        except Exception:
            self._st_model = None

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        if self._st_model is not None:
            vecs = self._st_model.encode(list(texts), normalize_embeddings=True)
            return vecs.tolist()
        return [self._hash_embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        if self._st_model is not None:
            vec = self._st_model.encode([text], normalize_embeddings=True)[0]
            return vec.tolist()
        return self._hash_embed(text)

    def _hash_embed(self, text: str) -> list[float]:
        """Deterministic 384-dim L2-normalized semantic-hash + character-trigram embedding."""
        vec = np.zeros(self.dim, dtype=np.float32)
        cleaned = re.sub(r"[^a-z0-9\s\-_]", " ", (text or "").lower())
        tokens = [t for t in cleaned.split() if len(t) > 1]

        features: list[tuple[str, float]] = []
        for tok in tokens:
            features.append((f"w:{tok}", 1.5))
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"c:{tok[i:i+3]}", 0.35))
        for i in range(len(tokens) - 1):
            features.append((f"b:{tokens[i]}_{tokens[i+1]}", 1.2))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            val = int.from_bytes(digest, "little")
            bucket = val % self.dim
            sign = 1.0 if ((val >> 8) & 1) == 0 else -1.0
            vec[bucket] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec.tolist()


@lru_cache(maxsize=1)
def get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    return EmbeddingProvider(model_name=settings.EMBEDDING_MODEL)
