"""
rag/vector_store.py
-------------------
Qdrant vector store client with automatic fallback to an in-process NumPy cosine
vector index when a Qdrant server or qdrant-client package is unavailable.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from backend.app.config import get_settings


@dataclass
class VectorRecord:
    point_id: str
    vector: list[float]
    payload: dict[str, Any]


class VectorStore:
    """Unified vector store interface backed by Qdrant or persisted NumPy store."""

    def __init__(self, collection_name: str, vector_dim: int = 384) -> None:
        self.collection_name = collection_name
        self.vector_dim = vector_dim
        self._lock = threading.Lock()
        self._records: dict[str, VectorRecord] = {}
        self._qdrant = None
        self.backend_name = "local-numpy-qdrant-compat"
        self._persist_path = Path(__file__).resolve().parent.parent / "ml" / "artifacts" / "vector_index.json"

        settings = get_settings()
        if settings.QDRANT_URL:
            try:
                from qdrant_client import QdrantClient
                from qdrant_client.models import Distance, VectorParams

                client = QdrantClient(
                    url=settings.QDRANT_URL,
                    api_key=settings.QDRANT_API_KEY or None,
                    timeout=3.0,
                )
                collections = [c.name for c in client.get_collections().collections]
                if collection_name not in collections:
                    client.create_collection(
                        collection_name=collection_name,
                        vectors_config=VectorParams(size=vector_dim, distance=Distance.COSINE),
                    )
                self._qdrant = client
                self.backend_name = "qdrant"
            except Exception:
                self._qdrant = None

        if self._qdrant is None:
            self._load_local()

    def _load_local(self) -> None:
        if self._persist_path.exists():
            try:
                data = json.loads(self._persist_path.read_text(encoding="utf-8"))
                for item in data:
                    self._records[item["point_id"]] = VectorRecord(
                        point_id=item["point_id"],
                        vector=item["vector"],
                        payload=item["payload"],
                    )
            except Exception:
                self._records = {}

    def _save_local(self) -> None:
        try:
            self._persist_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = [
                {"point_id": r.point_id, "vector": r.vector, "payload": r.payload}
                for r in self._records.values()
            ]
            self._persist_path.write_text(json.dumps(serialized), encoding="utf-8")
        except Exception:
            pass

    def upsert(self, points: list[VectorRecord]) -> None:
        if not points:
            return
        if self._qdrant is not None:
            try:
                from qdrant_client.models import PointStruct

                self._qdrant.upsert(
                    collection_name=self.collection_name,
                    points=[
                        PointStruct(id=p.point_id, vector=p.vector, payload=p.payload)
                        for p in points
                    ],
                )
                return
            except Exception:
                pass

        with self._lock:
            for p in points:
                self._records[p.point_id] = p
            self._save_local()

    def delete_by_article_id(self, article_id: int) -> None:
        if self._qdrant is not None:
            try:
                from qdrant_client.models import FieldCondition, Filter, MatchValue

                self._qdrant.delete(
                    collection_name=self.collection_name,
                    points_selector=Filter(
                        must=[FieldCondition(key="article_id", match=MatchValue(value=article_id))]
                    ),
                )
                return
            except Exception:
                pass

        with self._lock:
            to_delete = [
                pid for pid, rec in self._records.items() if rec.payload.get("article_id") == article_id
            ]
            for pid in to_delete:
                del self._records[pid]
            self._save_local()

    def clear(self) -> None:
        with self._lock:
            self._records.clear()
            self._save_local()

    def search(
        self,
        query_vector: list[float],
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        filters = {k: v for k, v in (filters or {}).items() if v is not None and v != ""}

        if self._qdrant is not None:
            try:
                from qdrant_client.models import FieldCondition, Filter, MatchValue

                q_filter = None
                if filters:
                    q_filter = Filter(
                        must=[
                            FieldCondition(key=k, match=MatchValue(value=v))
                            for k, v in filters.items()
                        ]
                    )
                hits = self._qdrant.search(
                    collection_name=self.collection_name,
                    query_vector=query_vector,
                    query_filter=q_filter,
                    limit=top_k,
                )
                return [
                    {"point_id": str(h.id), "score": float(h.score), "payload": dict(h.payload or {})}
                    for h in hits
                ]
            except Exception:
                pass

        with self._lock:
            candidates = []
            for rec in self._records.values():
                if all(rec.payload.get(k) == v for k, v in filters.items()):
                    candidates.append(rec)

            if not candidates:
                return []

            q = np.array(query_vector, dtype=np.float32)
            q_norm = float(np.linalg.norm(q))
            if q_norm > 0:
                q = q / q_norm

            mat = np.array([c.vector for c in candidates], dtype=np.float32)
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            norms[norms == 0] = 1.0
            mat = mat / norms
            scores = mat @ q

            order = np.argsort(scores)[::-1][:top_k]
            return [
                {
                    "point_id": candidates[int(i)].point_id,
                    "score": round(float(scores[int(i)]), 4),
                    "payload": dict(candidates[int(i)].payload),
                }
                for i in order
            ]

    def list_all(self) -> list[VectorRecord]:
        with self._lock:
            return list(self._records.values())

    @staticmethod
    def new_point_id() -> str:
        return str(uuid.uuid4())
