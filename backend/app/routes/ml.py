"""
backend/app/routes/ml.py
------------------------
REST APIs for ML inference, duplicate detection, sentiment analysis, SLA prediction,
team assignment recommendation, and model evaluation metrics.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models import ModelPrediction, ModelVersion, SupportTeam, Ticket, User
from backend.app.schemas import DuplicateCheckRequest, MLPredictRequest
from backend.app.security import get_current_user, require_roles, sanitize_prompt_input
from ml.inference import (
    analyze_sentiment,
    detect_duplicate_tickets,
    predict_category,
    predict_priority,
    predict_sla_breach,
    recommend_assignment,
)
from ml.train_models import run_training_pipeline

router = APIRouter(prefix="/api/v1/ml", tags=["Machine Learning"])


@router.post("/classify")
def classify_ticket(
    payload: MLPredictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sanitized, _ = sanitize_prompt_input(f"{payload.title} {payload.description}")
    res = predict_category(payload.title, sanitized)
    db.add(
        ModelPrediction(
            task_type="ticket_classification",
            model_version=res["model_version"],
            predicted_label=res["predicted_category"],
            confidence=res["confidence"],
            latency_ms=res["latency_ms"],
            metadata_json={"algorithm": res["algorithm"]},
        )
    )
    db.commit()
    return res


@router.post("/predict-priority")
def predict_ticket_priority(
    payload: MLPredictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sanitized, _ = sanitize_prompt_input(payload.description)
    res = predict_priority(
        title=payload.title,
        description=sanitized,
        affected_service=payload.affected_service,
        impact=payload.impact,
        urgency=payload.urgency,
    )
    sentiment = analyze_sentiment(sanitized)
    db.add(
        ModelPrediction(
            task_type="priority_prediction",
            model_version=res["model_version"],
            predicted_label=res["predicted_priority"],
            confidence=res["confidence"],
            latency_ms=res["latency_ms"],
            metadata_json={"requires_human_review": res["requires_human_review"]},
        )
    )
    db.commit()
    return {**res, "sentiment_advisory": sentiment}


@router.post("/check-duplicates")
def check_duplicates(
    payload: DuplicateCheckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Ticket)
    if current_user.role == "employee":
        # User-level isolation: employees see similarity against their own tickets
        # plus anonymized non-confidential public outage titles if needed; keep strict isolation here.
        query = query.filter(Ticket.created_by == current_user.id)

    tickets = query.order_by(Ticket.created_at.desc()).limit(100).all()
    corpus = [
        {
            "id": t.id,
            "ticket_number": t.ticket_number,
            "title": t.title,
            "description": t.redacted_description or t.description,
            "status": t.status,
            "category_name": t.category_name,
        }
        for t in tickets
    ]
    matches = detect_duplicate_tickets(
        f"{payload.title} {payload.description}",
        corpus,
        threshold=payload.threshold,
        top_k=5,
    )
    return {"matches": matches, "checked_count": len(corpus)}


@router.post("/predict-sla")
def predict_sla(
    payload: MLPredictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = predict_category(payload.title, payload.description)["predicted_category"]
    prio = predict_priority(
        payload.title,
        payload.description,
        payload.affected_service,
        payload.impact,
        payload.urgency,
    )["predicted_priority"]
    open_count = db.query(Ticket).filter(Ticket.status.notin_(["Resolved", "Closed"])).count()
    res = predict_sla_breach(
        title=payload.title,
        description=payload.description,
        category=cat,
        priority=prio,
        affected_service=payload.affected_service,
        impact=payload.impact,
        urgency=payload.urgency,
        team_backlog=open_count,
    )
    return {"predicted_category": cat, "predicted_priority": prio, **res}


@router.post("/recommend-assignment")
def recommend_team_assignment(
    payload: MLPredictRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = predict_category(payload.title, payload.description)["predicted_category"]
    teams_rows = db.query(SupportTeam).filter_by(is_active=True).all()
    eng_rows = db.query(User).filter(User.role == "support", User.is_active.is_(True)).all()

    teams = []
    for team in teams_rows:
        active = db.query(Ticket).filter(
            Ticket.assigned_team_id == team.id,
            Ticket.status.notin_(["Resolved", "Closed"]),
        ).count()
        teams.append(
            {
                "id": team.id,
                "name": team.name,
                "specialization": team.specialization,
                "skills": team.skills,
                "max_capacity": team.max_capacity,
                "is_active": team.is_active,
                "active_tickets": active,
            }
        )

    engineers = []
    for eng in eng_rows:
        active = db.query(Ticket).filter(
            Ticket.assigned_to == eng.id,
            Ticket.status.notin_(["Resolved", "Closed"]),
        ).count()
        engineers.append(
            {
                "id": eng.id,
                "name": eng.name,
                "team_id": eng.team_id,
                "skills": eng.skills,
                "is_active": eng.is_active,
                "active_tickets": active,
            }
        )
    return {"predicted_category": cat, **recommend_assignment(cat, teams, engineers)}


@router.get("/evaluation")
def get_model_evaluation(
    current_user: User = Depends(require_roles("admin", "support")),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    report_path = settings.ML_ARTIFACTS_DIR / "evaluation_report.json"
    if not report_path.exists():
        report = run_training_pipeline()
    else:
        report = json.loads(report_path.read_text(encoding="utf-8"))

    versions = db.query(ModelVersion).order_by(ModelVersion.trained_at.desc()).all()
    return {
        "evaluation_report": report,
        "registered_versions": [
            {
                "id": v.id,
                "model_name": v.model_name,
                "algorithm": v.algorithm,
                "version": v.version,
                "artifact_path": v.artifact_path,
                "metrics": v.metrics,
                "is_active": v.is_active,
                "trained_at": v.trained_at.isoformat(),
            }
            for v in versions
        ],
    }


@router.post("/retrain")
def retrain_models(current_user: User = Depends(require_roles("admin"))):
    report = run_training_pipeline()
    return {"status": "retrained", "dataset": report["dataset"], "best_classifier": report["ticket_classification"]["best_algorithm"]}
