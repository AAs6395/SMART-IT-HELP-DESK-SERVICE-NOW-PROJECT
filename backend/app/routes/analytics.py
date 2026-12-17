"""
backend/app/routes/analytics.py
-------------------------------
Enterprise Analytics & SLA Monitoring REST APIs:
- Overview KPIs (total, open, resolved, critical, avg resolution time, SLA compliance, predicted breaches)
- Distribution by category, priority, and status
- Support team workload & resolution performance
- User satisfaction (Feedback ratings)
- ML & RAG evaluation summaries
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models import (
    ApprovalRequest,
    Feedback,
    SupportTeam,
    Ticket,
    User,
)
from backend.app.security import get_current_user

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics & SLA"])


def _is_breached(ticket: Ticket, now: datetime) -> bool:
    deadline = ticket.sla_deadline
    if not deadline:
        return False
    if deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)
    if ticket.status in ("Resolved", "Closed"):
        res = ticket.resolved_at
        if res:
            if res.tzinfo is None:
                res = res.replace(tzinfo=timezone.utc)
            return res > deadline
        return False
    return now > deadline


@router.get("/overview")
def analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    query = db.query(Ticket)
    if current_user.role == "employee":
        query = query.filter(Ticket.created_by == current_user.id)
    elif current_user.role == "support":
        query = query.filter(
            (Ticket.assigned_to == current_user.id) | (Ticket.assigned_team_id == current_user.team_id)
        )

    tickets = query.all()
    total = len(tickets)
    open_count = sum(1 for t in tickets if t.status not in ("Resolved", "Closed"))
    resolved_count = sum(1 for t in tickets if t.status in ("Resolved", "Closed"))
    critical_count = sum(1 for t in tickets if t.priority == "Critical" and t.status not in ("Resolved", "Closed"))

    resolution_hours = []
    breached_count = 0
    predicted_breaches = 0
    for t in tickets:
        if _is_breached(t, now):
            breached_count += 1
        if t.sla_breach_predicted and t.status not in ("Resolved", "Closed"):
            predicted_breaches += 1
        if t.resolved_at and t.created_at:
            c = t.created_at.replace(tzinfo=timezone.utc) if t.created_at.tzinfo is None else t.created_at
            r = t.resolved_at.replace(tzinfo=timezone.utc) if t.resolved_at.tzinfo is None else t.resolved_at
            resolution_hours.append(max(0.0, (r - c).total_seconds() / 3600.0))

    avg_res_hours = round(sum(resolution_hours) / len(resolution_hours), 2) if resolution_hours else 0.0
    sla_compliance_pct = round(((total - breached_count) / total) * 100.0, 1) if total > 0 else 100.0

    # Distributions
    by_category: dict[str, int] = {}
    by_priority: dict[str, int] = {"Low": 0, "Medium": 0, "High": 0, "Critical": 0}
    by_status: dict[str, int] = {}
    for t in tickets:
        by_category[t.category_name] = by_category.get(t.category_name, 0) + 1
        by_priority[t.priority] = by_priority.get(t.priority, 0) + 1
        by_status[t.status] = by_status.get(t.status, 0) + 1

    # Team performance
    teams = db.query(SupportTeam).all()
    team_perf = []
    for team in teams:
        t_list = [t for t in tickets if t.assigned_team_id == team.id]
        team_perf.append(
            {
                "team_id": team.id,
                "team_name": team.name,
                "total": len(t_list),
                "open": sum(1 for x in t_list if x.status not in ("Resolved", "Closed")),
                "resolved": sum(1 for x in t_list if x.status in ("Resolved", "Closed")),
                "capacity": team.max_capacity,
            }
        )

    # Satisfaction
    fb_rows = db.query(Feedback).all()
    avg_rating = round(sum(f.rating for f in fb_rows) / len(fb_rows), 2) if fb_rows else 0.0
    ai_helpful_pct = (
        round((sum(1 for f in fb_rows if f.was_ai_helpful) / len(fb_rows)) * 100.0, 1)
        if fb_rows
        else 0.0
    )

    pending_approvals = db.query(ApprovalRequest).filter_by(status="Pending").count()

    # Load actual ML & RAG evaluation metrics if present
    settings = get_settings()
    ml_summary = {}
    eval_path = settings.ML_ARTIFACTS_DIR / "evaluation_report.json"
    if eval_path.exists():
        ml_report = json.loads(eval_path.read_text(encoding="utf-8"))
        best_algo = ml_report.get("ticket_classification", {}).get("best_algorithm")
        best_row = next(
            (r for r in ml_report.get("ticket_classification", {}).get("comparison", []) if r["algorithm"] == best_algo),
            {},
        )
        ml_summary = {
            "best_classifier": best_algo,
            "classifier_accuracy": best_row.get("accuracy"),
            "classifier_macro_f1": best_row.get("macro_f1"),
            "priority_accuracy": ml_report.get("priority_prediction", {}).get("accuracy"),
            "sla_roc_auc": ml_report.get("sla_breach_prediction", {}).get("roc_auc"),
        }

    return {
        "kpis": {
            "total_tickets": total,
            "open_tickets": open_count,
            "resolved_tickets": resolved_count,
            "critical_incidents": critical_count,
            "avg_resolution_hours": avg_res_hours,
            "sla_compliance_pct": sla_compliance_pct,
            "sla_breached_count": breached_count,
            "predicted_sla_breaches": predicted_breaches,
            "pending_approvals": pending_approvals,
            "avg_satisfaction_rating": avg_rating,
            "ai_helpful_pct": ai_helpful_pct,
            "feedback_count": len(fb_rows),
        },
        "distributions": {
            "by_category": [{"name": k, "count": v} for k, v in sorted(by_category.items())],
            "by_priority": [{"name": k, "count": v} for k, v in by_priority.items()],
            "by_status": [{"name": k, "count": v} for k, v in by_status.items()],
        },
        "team_performance": team_perf,
        "ml_summary": ml_summary,
    }


@router.get("/sla-monitoring")
def sla_monitoring(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    query = db.query(Ticket).filter(Ticket.status.notin_(["Resolved", "Closed"]))
    if current_user.role == "employee":
        query = query.filter(Ticket.created_by == current_user.id)
    elif current_user.role == "support":
        query = query.filter(
            (Ticket.assigned_to == current_user.id) | (Ticket.assigned_team_id == current_user.team_id)
        )

    active = query.order_by(Ticket.sla_deadline.asc()).all()
    items = []
    for t in active:
        deadline = t.sla_deadline
        if deadline and deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        rem_sec = int((deadline - now).total_seconds()) if deadline else 0
        items.append(
            {
                "id": t.id,
                "ticket_number": t.ticket_number,
                "title": t.title,
                "priority": t.priority,
                "status": t.status,
                "category_name": t.category_name,
                "assigned_team": t.assigned_team.name if t.assigned_team else "Unassigned",
                "sla_deadline": deadline.isoformat() if deadline else None,
                "seconds_remaining": max(0, rem_sec),
                "is_breached": rem_sec <= 0 if deadline else False,
                "sla_breach_risk": t.sla_breach_risk or 0.0,
                "sla_breach_predicted": t.sla_breach_predicted,
            }
        )
    return {"active_sla_tickets": items}
