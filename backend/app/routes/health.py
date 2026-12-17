"""
backend/app/routes/health.py
----------------------------
Health, readiness, and component telemetry endpoints.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from integrations.servicenow import ServiceNowClient
from rag.retriever import get_rag_service

router = APIRouter(tags=["Health"])


@router.get("/health")
@router.get("/api/v1/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    rag = get_rag_service()
    sn = ServiceNowClient()
    ml_ready = (settings.ML_ARTIFACTS_DIR / "ticket_classifier.joblib").exists()

    return {
        "status": "healthy" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "components": {
            "database": "connected" if db_ok else "error",
            "ml_artifacts_loaded": ml_ready,
            "vector_store": rag.vector_store.backend_name,
            "embedding_backend": rag.embeddings.backend_name,
            "servicenow_mode": sn.mode_label,
        },
    }
