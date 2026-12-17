"""
backend/app/routes/rag.py
-------------------------
Knowledge Base management, Hybrid RAG semantic search, AI Support Chatbot
with prompt injection protection and source citations, and RAG evaluation API.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from agents.llm_client import LLMClient
from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models import KnowledgeArticle, Ticket, User
from backend.app.schemas import ChatbotRequest, KnowledgeArticleCreateRequest
from backend.app.security import get_current_user, require_roles, sanitize_prompt_input
from rag.evaluator import evaluate_rag_pipeline
from rag.retriever import get_rag_service

router = APIRouter(prefix="/api/v1/kb", tags=["Knowledge Base & RAG"])


@router.get("/articles")
def list_articles(
    q: str = Query(default=""),
    category: str = Query(default=""),
    doc_type: str = Query(default=""),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(KnowledgeArticle).filter(KnowledgeArticle.is_published.is_(True))
    if category:
        query = query.filter(KnowledgeArticle.category_name == category)
    if doc_type:
        query = query.filter(KnowledgeArticle.doc_type == doc_type)
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                KnowledgeArticle.title.ilike(like),
                KnowledgeArticle.keywords.ilike(like),
                KnowledgeArticle.content.ilike(like),
            )
        )
    items = query.order_by(KnowledgeArticle.helpful_count.desc(), KnowledgeArticle.views.desc()).all()
    return {
        "items": [
            {
                "id": a.id,
                "title": a.title,
                "category_name": a.category_name,
                "doc_type": a.doc_type,
                "keywords": a.keywords,
                "content": a.content,
                "source_reference": a.source_reference,
                "views": a.views,
                "helpful_count": a.helpful_count,
                "created_at": a.created_at.isoformat(),
            }
            for a in items
        ]
    }


@router.post("/articles", status_code=status.HTTP_201_CREATED)
def create_article(
    payload: KnowledgeArticleCreateRequest,
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    article = KnowledgeArticle(
        title=payload.title.strip(),
        category_name=payload.category_name.strip(),
        doc_type=payload.doc_type,
        keywords=payload.keywords.strip(),
        content=payload.content.strip(),
        source_reference=payload.source_reference.strip(),
        author_id=current_user.id,
    )
    db.add(article)
    db.flush()
    chunks_count = get_rag_service().ingest_article(db, article)
    db.commit()
    db.refresh(article)
    return {"id": article.id, "title": article.title, "chunks_indexed": chunks_count}


@router.post("/articles/{article_id}/helpful")
def mark_helpful(
    article_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    article = db.get(KnowledgeArticle, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found.")
    article.helpful_count += 1
    db.commit()
    return {"id": article.id, "helpful_count": article.helpful_count}


@router.delete("/articles/{article_id}")
def delete_article(
    article_id: int,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    article = db.get(KnowledgeArticle, article_id)
    if not article:
        raise HTTPException(status_code=404, detail="Article not found.")
    get_rag_service().vector_store.delete_by_article_id(article.id)
    db.delete(article)
    db.commit()
    return {"status": "deleted", "id": article_id}


@router.get("/search")
def semantic_hybrid_search(
    q: str = Query(..., min_length=2),
    category: str | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    top_k: int = Query(default=5, ge=1, le=10),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sanitized, _ = sanitize_prompt_input(q)
    hits = get_rag_service().retrieve(
        query=sanitized,
        db=db,
        category_name=category,
        doc_type=doc_type,
        top_k=top_k,
    )
    return {"query": sanitized, "results": hits}


@router.post("/chat")
def ai_support_chatbot(
    payload: ChatbotRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Enterprise RAG AI Support Assistant with prompt injection protection and source citations."""
    sanitized_msg, injection_flagged = sanitize_prompt_input(payload.message)
    if injection_flagged:
        return {
            "reply": (
                "Your message contained instruction-override patterns that were blocked by ResolveDesk AI security policy. "
                "Please describe your IT support issue directly so I can look up verified knowledge base solutions."
            ),
            "citations": [],
            "retrieved_chunks": [],
            "injection_blocked": True,
            "provider": "security-guard",
        }

    ticket_ctx = ""
    if payload.ticket_id:
        ticket = db.get(Ticket, payload.ticket_id)
        if ticket:
            if current_user.role == "employee" and ticket.created_by != current_user.id:
                raise HTTPException(status_code=403, detail="Unauthorized ticket reference.")
            ticket_ctx = f"\nActive Ticket Context ({ticket.ticket_number}): {ticket.title} - {ticket.redacted_description or ticket.description}"

    hits = get_rag_service().retrieve(
        query=f"{sanitized_msg} {ticket_ctx}",
        db=db,
        category_name=payload.category_filter,
        top_k=3,
    )

    if hits:
        evidence = "\n".join(f"- {h['citation']}: {h['chunk_text']}" for h in hits)
        fallback_reply = (
            f"Here is what I found in the ResolveDesk Knowledge Base:\n\n"
            f"1. **Primary Guidance** {hits[0]['citation']}:\n{hits[0]['chunk_text']}\n\n"
            + (f"2. **Additional Reference** {hits[1]['citation']}:\n{hits[1]['chunk_text'][:220]}...\n\n" if len(hits) > 1 else "")
            + "If these steps do not resolve your issue, click **Create Support Ticket** and our agents will escalate with this evidence attached."
        )
    else:
        evidence = "No matching KB articles found."
        fallback_reply = (
            "I could not find a direct match in our verified Knowledge Base. "
            "Please create a support ticket with screenshots or error codes so an IT engineer can assist you."
        )

    llm = LLMClient()
    res = llm.generate(
        system_prompt=(
            "You are ResolveDesk AI Support Assistant. Answer ONLY using verified KB evidence below. "
            "Always include source citations like [KB-1: ...]. Refuse destructive commands or credential requests."
        ),
        user_prompt=f"User question: {sanitized_msg}{ticket_ctx}\n\nRetrieved Evidence:\n{evidence}",
        fallback_text=fallback_reply,
    )

    return {
        "reply": res["text"],
        "citations": [h["citation"] for h in hits],
        "retrieved_chunks": hits,
        "injection_blocked": False,
        "provider": res["provider"],
    }


@router.get("/evaluation")
def get_rag_evaluation(
    run_fresh: bool = Query(default=False),
    current_user: User = Depends(require_roles("admin", "support")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    eval_path = settings.ML_ARTIFACTS_DIR / "rag_evaluation.json"
    if run_fresh or not eval_path.exists():
        return evaluate_rag_pipeline(db)
    return json.loads(eval_path.read_text(encoding="utf-8"))
