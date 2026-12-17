"""
tests/test_rag.py
-----------------
Tests for RAG chunking, Qdrant/NumPy vector indexing, hybrid retrieval,
metadata filtering, source citations, and quantitative RAG evaluation.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.database import Base
from backend.app.seed import seed_database
from rag.chunker import chunk_document
from rag.evaluator import evaluate_rag_pipeline
from rag.retriever import HybridRAGService


def _memory_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    return Session()


def test_chunker_overlap_and_metadata():
    text = " ".join(f"word{i}" for i in range(250))
    chunks = chunk_document(text, chunk_size_words=100, overlap_words=20, base_metadata={"article_id": 7})
    assert len(chunks) >= 3
    assert chunks[0].metadata["article_id"] == 7
    assert chunks[1].chunk_index == 1


def test_hybrid_rag_retrieval_and_evaluation():
    db = _memory_session()
    try:
        seed_database(db, index_rag=False)
        rag = HybridRAGService()
        rag.reindex_all(db)

        hits = rag.retrieve(
            "Corporate VPN drops connection timeout",
            db=db,
            category_name="Network issues",
            top_k=3,
        )
        assert len(hits) >= 1
        assert "VPN" in hits[0]["title"]
        assert hits[0]["citation"].startswith("[KB-")

        eval_report = evaluate_rag_pipeline(db)
        assert eval_report["num_queries"] == 6
        metrics = eval_report["metrics"]
        assert metrics["context_recall"] >= 0.8
        assert metrics["citation_correctness"] >= 0.8
        assert metrics["faithfulness"] >= 0.7
    finally:
        db.close()
