"""
backend/app/routes/agents.py
----------------------------
REST APIs for running the 9-agent LangGraph incident resolution workflow,
inspecting agent execution logs, and reviewing human-in-the-loop approvals.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from agents.graph import run_incident_workflow
from backend.app.database import get_db
from backend.app.models import AgentExecutionLog, ApprovalRequest, Ticket, User
from backend.app.routes.tickets import _team_and_engineer_snapshots
from backend.app.schemas import AgentRunRequest
from backend.app.security import get_current_user, require_roles, sanitize_prompt_input

router = APIRouter(prefix="/api/v1/agents", tags=["Agentic AI"])


@router.post("/run-workflow")
def execute_agent_workflow(
    payload: AgentRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sanitized, _ = sanitize_prompt_input(payload.description)
    teams, engineers = _team_and_engineer_snapshots(db)
    result = dict(
        run_incident_workflow(
            title=payload.title,
            description=sanitized,
            affected_service=payload.affected_service,
            impact=payload.impact,
            urgency=payload.urgency,
            teams=teams,
            engineers=engineers,
            db=db,
        )
    )

    if payload.ticket_id:
        ticket = db.get(Ticket, payload.ticket_id)
        if ticket:
            for item in result.get("agent_logs") or []:
                db.add(
                    AgentExecutionLog(
                        ticket_id=ticket.id,
                        trace_id=item["trace_id"],
                        agent_name=item["agent_name"],
                        step_order=item["step_order"],
                        status=item["status"],
                        input_summary=item["input_summary"],
                        output_summary=item["output_summary"],
                        latency_ms=item["latency_ms"],
                        requires_human_approval=item["requires_human_approval"],
                    )
                )
            db.commit()

    return result


@router.get("/logs")
def list_agent_logs(
    ticket_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    query = db.query(AgentExecutionLog)
    if ticket_id:
        query = query.filter(AgentExecutionLog.ticket_id == ticket_id)
    logs = query.order_by(AgentExecutionLog.created_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "id": l.id,
                "ticket_id": l.ticket_id,
                "trace_id": l.trace_id,
                "agent_name": l.agent_name,
                "step_order": l.step_order,
                "status": l.status,
                "input_summary": l.input_summary,
                "output_summary": l.output_summary,
                "latency_ms": l.latency_ms,
                "requires_human_approval": l.requires_human_approval,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.get("/approvals")
def list_approval_requests(
    status_filter: str = Query(default="", alias="status"),
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    query = db.query(ApprovalRequest)
    if status_filter:
        query = query.filter(ApprovalRequest.status == status_filter)
    rows = query.order_by(ApprovalRequest.created_at.desc()).limit(100).all()
    return {
        "items": [
            {
                "id": r.id,
                "ticket_id": r.ticket_id,
                "ticket_number": r.ticket.ticket_number if r.ticket else None,
                "ticket_title": r.ticket.title if r.ticket else None,
                "requested_by_agent": r.requested_by_agent,
                "action_type": r.action_type,
                "action_description": r.action_description,
                "risk_level": r.risk_level,
                "status": r.status,
                "reviewer_notes": r.reviewer_notes,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
