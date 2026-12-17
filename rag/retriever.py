"""
rag/retriever.py
----------------
Enterprise Hybrid RAG engine:
- Document ingestion & chunking -> DocumentChunk + VectorStore
- Hybrid retrieval: Dense semantic search + Sparse BM25 keyword search (Reciprocal Rank Fusion)
- Metadata filtering (category_name, doc_type)
- Cross-feature reranking (semantic score + keyword coverage + exact phrase boost)
- Structured source citations
"""

from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache
from typing import Any

from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.models import DocumentChunk, KnowledgeArticle
from rag.chunker import chunk_document
from rag.embeddings import get_embedding_provider
from rag.vector_store import VectorRecord, VectorStore


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9_]+", (text or "").lower())


def _bm25_scores(query_tokens: list[str], docs_tokens: list[list[str]], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Compute BM25 relevance scores across chunk token lists."""
    n_docs = len(docs_tokens)
    if n_docs == 0 or not query_tokens:
        return [0.0] * n_docs

    avg_dl = sum(len(d) for d in docs_tokens) / max(n_docs, 1)
    df: Counter[str] = Counter()
    for d in docs_tokens:
        for term in set(d):
            df[term] += 1

    scores: list[float] = []
    for d in docs_tokens:
        dl = len(d)
        tf = Counter(d)
        score = 0.0
        for q_term in query_tokens:
            if q_term not in tf:
                continue
            freq = tf[q_term]
            idf = math.log((n_docs - df[q_term] + 0.5) / (df[q_term] + 0.5) + 1.0)
            denom = freq + k1 * (1.0 - b + b * (dl / max(avg_dl, 1.0)))
            score += idf * ((freq * (k1 + 1.0)) / max(denom, 1e-6))
        scores.append(score)
    return scores


class HybridRAGService:
    """Manages KB ingestion, hybrid retrieval, reranking, and source citations."""

    def __init__(self) -> None:
        settings = get_settings()
        self.embeddings = get_embedding_provider()
        self.vector_store = VectorStore(collection_name=settings.QDRANT_COLLECTION, vector_dim=384)

    def ingest_article(self, db: Session, article: KnowledgeArticle) -> int:
        """Chunk an article, store DocumentChunk rows, and upsert vectors."""
        # Remove previous chunks for re-indexing
        db.query(DocumentChunk).filter(DocumentChunk.article_id == article.id).delete()
        self.vector_store.delete_by_article_id(article.id)

        full_text = f"{article.title}\nCategory: {article.category_name}\nKeywords: {article.keywords}\n\n{article.content}"
        chunks = chunk_document(
            full_text,
            chunk_size_words=110,
            overlap_words=25,
            base_metadata={
                "article_id": article.id,
                "title": article.title,
                "category_name": article.category_name,
                "doc_type": article.doc_type,
                "source_reference": article.source_reference,
                "keywords": article.keywords,
            },
        )
        if not chunks:
            return 0

        vectors = self.embeddings.embed_documents([c.text for c in chunks])
        records: list[VectorRecord] = []
        for chunk, vec in zip(chunks, vectors):
            point_id = self.vector_store.new_point_id()
            payload = {**chunk.metadata, "chunk_text": chunk.text, "chunk_index": chunk.chunk_index}
            db.add(
                DocumentChunk(
                    article_id=article.id,
                    chunk_index=chunk.chunk_index,
                    chunk_text=chunk.text,
                    token_count=chunk.token_count,
                    qdrant_point_id=point_id,
                    metadata_json=payload,
                )
            )
            records.append(VectorRecord(point_id=point_id, vector=vec, payload=payload))

        self.vector_store.upsert(records)
        db.flush()
        return len(chunks)

    def reindex_all(self, db: Session) -> int:
        self.vector_store.clear()
        articles = db.query(KnowledgeArticle).filter(KnowledgeArticle.is_published.is_(True)).all()
        total_chunks = 0
        for article in articles:
            total_chunks += self.ingest_article(db, article)
        db.commit()
        return total_chunks

    def retrieve(
        self,
        query: str,
        db: Session | None = None,
        category_name: str | None = None,
        doc_type: str | None = None,
        top_k: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Execute hybrid search (dense semantic + sparse BM25 with RRF) + reranking,
        returning grounded evidence chunks with source citations.
        """
        if not query or not query.strip():
            return []

        filters: dict[str, Any] = {}
        if category_name:
            filters["category_name"] = category_name
        if doc_type:
            filters["doc_type"] = doc_type

        # Ensure index is populated if DB session provided and store empty
        if db is not None and len(self.vector_store.list_all()) == 0:
            self.reindex_all(db)

        q_vec = self.embeddings.embed_query(query)
        dense_hits = self.vector_store.search(q_vec, top_k=20, filters=filters)

        # Build sparse BM25 over candidate pool (all filtered records in vector store)
        all_records = self.vector_store.list_all()
        filtered_records = [
            r for r in all_records
            if all(r.payload.get(k) == v for k, v in filters.items())
        ]
        # Fallback if strict metadata filter returned zero hits
        if not filtered_records and filters:
            filtered_records = all_records
            dense_hits = self.vector_store.search(q_vec, top_k=20, filters=None)

        q_tokens = _tokenize(query)
        docs_tokens = [_tokenize(r.payload.get("chunk_text", "")) for r in filtered_records]
        bm25_vals = _bm25_scores(q_tokens, docs_tokens)

        sparse_ranked = sorted(
            zip(filtered_records, bm25_vals),
            key=lambda pair: pair[1],
            reverse=True,
        )[:20]

        # Reciprocal Rank Fusion (k=60)
        rrf_scores: dict[str, float] = {}
        payload_by_id: dict[str, dict[str, Any]] = {}
        dense_score_map: dict[str, float] = {}
        bm25_score_map: dict[str, float] = {}

        for rank, hit in enumerate(dense_hits, start=1):
            pid = hit["point_id"]
            rrf_scores[pid] = rrf_scores.get(pid, 0.0) + 1.0 / (60.0 + rank)
            payload_by_id[pid] = hit["payload"]
            dense_score_map[pid] = float(hit["score"])

        for rank, (rec, bm25_score) in enumerate(sparse_ranked, start=1):
            pid = rec.point_id
            rrf_scores[pid] = rrf_scores.get(pid, 0.0) + 1.0 / (60.0 + rank)
            payload_by_id[pid] = rec.payload
            bm25_score_map[pid] = float(bm25_score)

        # Reranker: query-token coverage + exact title/keyword boost + RRF
        q_set = set(q_tokens)
        reranked: list[dict[str, Any]] = []
        for pid, rrf in rrf_scores.items():
            payload = payload_by_id[pid]
            chunk_text = payload.get("chunk_text", "")
            title = payload.get("title", "")
            keywords = payload.get("keywords", "")
            chunk_tokens = set(_tokenize(chunk_text))
            title_tokens = set(_tokenize(f"{title} {keywords}"))

            overlap = len(q_set & chunk_tokens) / max(len(q_set), 1)
            title_overlap = len(q_set & title_tokens) / max(len(q_set), 1)
            dense_s = dense_score_map.get(pid, 0.0)
            bm25_s = min(bm25_score_map.get(pid, 0.0) / 8.0, 1.0)

            rerank_score = round(0.42 * dense_s + 0.25 * bm25_s + 0.20 * overlap + 0.13 * title_overlap + rrf, 4)
            article_id = payload.get("article_id")
            citation = f"[KB-{article_id}: {title} ({payload.get('doc_type', 'guide')})]"
            reranked.append(
                {
                    "point_id": pid,
                    "article_id": article_id,
                    "title": title,
                    "category_name": payload.get("category_name", ""),
                    "doc_type": payload.get("doc_type", "troubleshooting_guide"),
                    "source_reference": payload.get("source_reference", "Internal IT KB"),
                    "citation": citation,
                    "chunk_text": chunk_text,
                    "dense_score": round(dense_s, 4),
                    "bm25_score": round(bm25_score_map.get(pid, 0.0), 4),
                    "rerank_score": rerank_score,
                }
            )

        reranked.sort(key=lambda x: x["rerank_score"], reverse=True)
        # Deduplicate by article_id while keeping highest-scoring chunk per article
        seen_articles: set[Any] = set()
        unique_results: list[dict[str, Any]] = []
        for item in reranked:
            art_id = item["article_id"]
            if art_id not in seen_articles:
                seen_articles.add(art_id)
                unique_results.append(item)
            if len(unique_results) >= top_k:
                break
        return unique_results


@lru_cache(maxsize=1)
def get_rag_service() -> HybridRAGService:
    return HybridRAGService()
