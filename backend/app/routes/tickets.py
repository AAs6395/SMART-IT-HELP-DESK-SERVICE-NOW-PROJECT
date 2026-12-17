"""
backend/app/routes/tickets.py
-----------------------------
REST APIs for ticket lifecycle management:
- Create ticket (with AI LangGraph triage, duplicate check, redaction, SLA, notifications)
- List / search / filter / paginate tickets (strict role-based data isolation)
- Ticket details (comments, history, agent logs, approval requests, citations, SLA countdown)
- Comments, status updates, assignment, human priority review override, approval decisions, feedback
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from agents.graph import run_incident_workflow
from backend.app.database import get_db
from backend.app.models import (
    AgentExecutionLog,
    ApprovalRequest,
    Feedback,
    ModelPrediction,
    Notification,
    SLAPolicy,
    SupportTeam,
    Ticket,
    TicketAssignment,
    TicketCategory,
    TicketComment,
    TicketHistory,
    User,
)
from backend.app.schemas import (
    ApprovalDecisionRequest,
    FeedbackRequest,
    TicketAssignRequest,
    TicketCommentRequest,
    TicketCreateRequest,
    TicketPriorityOverrideRequest,
    TicketStatusUpdateRequest,
)
from backend.app.security import (
    get_current_user,
    redact_sensitive_info,
    require_roles,
    sanitize_prompt_input,
    write_audit_log,
)
from integrations.email_service import send_email_notification
from integrations.servicenow import ServiceNowClient
from ml.inference import detect_duplicate_tickets

router = APIRouter(prefix="/api/v1/tickets", tags=["Tickets"])


def _next_ticket_number(db: Session) -> str:
    last = db.query(Ticket).order_by(Ticket.id.desc()).first()
    num = 1001
    if last and last.ticket_number and "-" in last.ticket_number:
        try:
            num = int(last.ticket_number.split("-")[1]) + 1
        except ValueError:
            num = 1001 + db.query(Ticket).count()
    while db.query(Ticket).filter_by(ticket_number=f"TKT-{num}").first():
        num += 1
    return f"TKT-{num}"


def _get_accessible_ticket(ticket_id: int, user: User, db: Session) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    if user.role == "employee" and ticket.created_by != user.id:
        raise HTTPException(status_code=403, detail="Access denied: you may only view your own tickets.")
    if user.role == "support":
        # Support engineers can view tickets assigned to them or their team (or unassigned queue)
        if ticket.assigned_to not in (None, user.id) and ticket.assigned_team_id != user.team_id:
            raise HTTPException(status_code=403, detail="Access denied: ticket belongs to another support team.")
    return ticket


def _serialize_ticket(ticket: Ticket, db: Session) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    deadline = ticket.sla_deadline
    if deadline and deadline.tzinfo is None:
        deadline = deadline.replace(tzinfo=timezone.utc)

    sla_state = "on_track"
    seconds_remaining = 0
    if ticket.status in ("Resolved", "Closed"):
        resolved_at = ticket.resolved_at
        if resolved_at and resolved_at.tzinfo is None:
            resolved_at = resolved_at.replace(tzinfo=timezone.utc)
        sla_state = "breached" if (deadline and resolved_at and resolved_at > deadline) else "met"
    elif deadline:
        diff = (deadline - now).total_seconds()
        if diff <= 0:
            sla_state = "breached"
        elif diff < 3600 * 2:
            sla_state = "warning"
        seconds_remaining = max(0, int(diff))

    return {
        "id": ticket.id,
        "ticket_number": ticket.ticket_number,
        "title": ticket.title,
        "description": ticket.redacted_description or ticket.description,
        "category_name": ticket.category_name,
        "priority": ticket.priority,
        "status": ticket.status,
        "affected_service": ticket.affected_service,
        "impact": ticket.impact,
        "urgency": ticket.urgency,
        "predicted_category": ticket.predicted_category,
        "category_confidence": ticket.category_confidence,
        "predicted_priority": ticket.predicted_priority,
        "priority_confidence": ticket.priority_confidence,
        "requires_priority_review": ticket.requires_priority_review,
        "sentiment_label": ticket.sentiment_label,
        "sentiment_score": ticket.sentiment_score,
        "sla_breach_risk": ticket.sla_breach_risk,
        "sla_breach_predicted": ticket.sla_breach_predicted,
        "ai_recommended_solution": ticket.ai_recommended_solution,
        "ai_citations": ticket.ai_citations or [],
        "duplicate_of_ticket_id": ticket.duplicate_of_ticket_id,
        "similarity_score": ticket.similarity_score,
        "created_by": ticket.created_by,
        "creator_name": ticket.creator.name if ticket.creator else None,
        "assigned_to": ticket.assigned_to,
        "assignee_name": ticket.assignee.name if ticket.assignee else None,
        "assigned_team_id": ticket.assigned_team_id,
        "assigned_team_name": ticket.assigned_team.name if ticket.assigned_team else None,
        "sla_deadline": deadline.isoformat() if deadline else None,
        "sla_state": sla_state,
        "sla_seconds_remaining": seconds_remaining,
        "resolution_notes": ticket.resolution_notes,
        "servicenow_sys_id": ticket.servicenow_sys_id,
        "servicenow_number": ticket.servicenow_number,
        "servicenow_sync_status": ticket.servicenow_sync_status,
        "created_at": ticket.created_at.isoformat() if ticket.created_at else None,
        "updated_at": ticket.updated_at.isoformat() if ticket.updated_at else None,
        "resolved_at": ticket.resolved_at.isoformat() if ticket.resolved_at else None,
    }


def _team_and_engineer_snapshots(db: Session) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    teams_rows = db.query(SupportTeam).filter_by(is_active=True).all()
    eng_rows = db.query(User).filter(User.role == "support", User.is_active.is_(True)).all()
    teams = [
        {
            "id": t.id,
            "name": t.name,
            "specialization": t.specialization,
            "skills": t.skills or [],
            "max_capacity": t.max_capacity,
            "is_active": t.is_active,
            "active_tickets": db.query(Ticket)
            .filter(Ticket.assigned_team_id == t.id, Ticket.status.notin_(["Resolved", "Closed"]))
            .count(),
        }
        for t in teams_rows
    ]
    engineers = [
        {
            "id": e.id,
            "name": e.name,
            "team_id": e.team_id,
            "skills": e.skills or [],
            "is_active": e.is_active,
            "active_tickets": db.query(Ticket)
            .filter(Ticket.assigned_to == e.id, Ticket.status.notin_(["Resolved", "Closed"]))
            .count(),
        }
        for e in eng_rows
    ]
    return teams, engineers


@router.get("")
def list_tickets(
    q: str = Query(default="", max_length=120),
    status_filter: str = Query(default="", alias="status"),
    priority: str = Query(default=""),
    category: str = Query(default=""),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Ticket)
    if current_user.role == "employee":
        query = query.filter(Ticket.created_by == current_user.id)
    elif current_user.role == "support":
        query = query.filter(
            or_(
                Ticket.assigned_to == current_user.id,
                Ticket.assigned_team_id == current_user.team_id,
                Ticket.assigned_to.is_(None),
            )
        )

    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Ticket.ticket_number.ilike(like),
                Ticket.title.ilike(like),
                Ticket.description.ilike(like),
                Ticket.category_name.ilike(like),
            )
        )
    if status_filter:
        query = query.filter(Ticket.status == status_filter)
    if priority:
        query = query.filter(Ticket.priority == priority)
    if category:
        query = query.filter(Ticket.category_name == category)

    if sort == "oldest":
        query = query.order_by(Ticket.created_at.asc())
    elif sort == "priority":
        query = query.order_by(
            case(
                (Ticket.priority == "Critical", 1),
                (Ticket.priority == "High", 2),
                (Ticket.priority == "Medium", 3),
                else_=4,
            ),
            Ticket.created_at.desc(),
        )
    else:
        query = query.order_by(Ticket.created_at.desc())

    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [_serialize_ticket(t, db) for t in items],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sanitized_desc, injection_flagged = sanitize_prompt_input(payload.description)
    redacted_desc = redact_sensitive_info(payload.description)

    # Duplicate check against accessible tickets
    dup_query = db.query(Ticket)
    if current_user.role == "employee":
        dup_query = dup_query.filter(Ticket.created_by == current_user.id)
    existing_corpus = [
        {
            "id": t.id,
            "ticket_number": t.ticket_number,
            "title": t.title,
            "description": t.redacted_description or t.description,
            "status": t.status,
            "category_name": t.category_name,
        }
        for t in dup_query.order_by(Ticket.created_at.desc()).limit(60).all()
    ]
    duplicates = detect_duplicate_tickets(
        f"{payload.title} {sanitized_desc}", existing_corpus, threshold=0.55, top_k=2
    )

    workflow_result: dict[str, Any] = {}
    if payload.run_ai_triage:
        teams, engineers = _team_and_engineer_snapshots(db)
        workflow_result = dict(
            run_incident_workflow(
                title=payload.title,
                description=sanitized_desc,
                affected_service=payload.affected_service,
                impact=payload.impact,
                urgency=payload.urgency,
                teams=teams,
                engineers=engineers,
                db=db,
            )
        )

    cls_res = workflow_result.get("classification") or {}
    prio_res = workflow_result.get("priority") or {}
    sent_res = workflow_result.get("sentiment") or {}
    sla_res = workflow_result.get("sla_prediction") or {}
    res_out = workflow_result.get("resolution") or {}
    assign_out = workflow_result.get("assignment") or {}
    pending_approvals = workflow_result.get("pending_approvals") or []

    final_category = payload.category_name or cls_res.get("predicted_category") or "Other issues"
    final_priority = payload.priority or prio_res.get("predicted_priority") or "Medium"

    cat_obj = db.query(TicketCategory).filter_by(name=final_category).first()
    sla_pol = db.query(SLAPolicy).filter_by(priority=final_priority).first()
    now = datetime.now(timezone.utc)
    sla_hours = sla_pol.resolution_time_hours if sla_pol else 24

    initial_status = "Pending Approval" if pending_approvals else ("Assigned" if assign_out.get("recommended_engineer_id") else "Open")

    ticket = Ticket(
        ticket_number=_next_ticket_number(db),
        title=payload.title.strip(),
        description=redacted_desc,
        redacted_description=redacted_desc,
        category_id=cat_obj.id if cat_obj else None,
        category_name=final_category,
        priority=final_priority,
        status=initial_status,
        affected_service=workflow_result.get("affected_service") or payload.affected_service,
        impact=payload.impact,
        urgency=payload.urgency,
        predicted_category=cls_res.get("predicted_category"),
        category_confidence=cls_res.get("confidence"),
        predicted_priority=prio_res.get("predicted_priority"),
        priority_confidence=prio_res.get("confidence"),
        requires_priority_review=bool(prio_res.get("requires_human_review", final_priority == "Critical")),
        sentiment_label=sent_res.get("label"),
        sentiment_score=sent_res.get("score"),
        sla_breach_risk=sla_res.get("breach_probability"),
        sla_breach_predicted=bool(sla_res.get("will_breach", False)),
        ai_recommended_solution=res_out.get("recommended_steps"),
        ai_citations=res_out.get("citations") or [],
        duplicate_of_ticket_id=duplicates[0]["ticket_id"] if duplicates else None,
        similarity_score=duplicates[0]["similarity_score"] if duplicates else None,
        created_by=current_user.id,
        assigned_team_id=assign_out.get("recommended_team_id") or (cat_obj.default_team_id if cat_obj else None),
        assigned_to=assign_out.get("recommended_engineer_id"),
        sla_policy_id=sla_pol.id if sla_pol else None,
        sla_deadline=now + timedelta(hours=sla_hours),
    )
    db.add(ticket)
    db.flush()

    # Record assignment & history
    if ticket.assigned_team_id or ticket.assigned_to:
        db.add(
            TicketAssignment(
                ticket_id=ticket.id,
                team_id=ticket.assigned_team_id,
                assignee_id=ticket.assigned_to,
                assignment_reason=assign_out.get("reason", "AI Assignment Recommendation"),
                is_auto_recommended=True,
            )
        )

    db.add(
        TicketHistory(
            ticket_id=ticket.id,
            changed_by=current_user.id,
            old_status=None,
            new_status=ticket.status,
            activity_description=(
                f"Ticket {ticket.ticket_number} created. AI triage classified as '{final_category}' "
                f"with '{final_priority}' priority."
            ),
        )
    )

    # Persist Agent execution logs
    for log_item in workflow_result.get("agent_logs") or []:
        db.add(
            AgentExecutionLog(
                ticket_id=ticket.id,
                trace_id=log_item["trace_id"],
                agent_name=log_item["agent_name"],
                step_order=log_item["step_order"],
                status=log_item["status"],
                input_summary=log_item["input_summary"],
                output_summary=log_item["output_summary"],
                latency_ms=log_item["latency_ms"],
                requires_human_approval=log_item["requires_human_approval"],
            )
        )

    # Persist Model predictions
    if cls_res:
        db.add(
            ModelPrediction(
                ticket_id=ticket.id,
                task_type="ticket_classification",
                model_version=cls_res.get("model_version", "v1.0.0"),
                predicted_label=cls_res["predicted_category"],
                confidence=cls_res["confidence"],
                latency_ms=cls_res.get("latency_ms", 0.0),
            )
        )
    if prio_res:
        db.add(
            ModelPrediction(
                ticket_id=ticket.id,
                task_type="priority_prediction",
                model_version=prio_res.get("model_version", "v1.0.0"),
                predicted_label=prio_res["predicted_priority"],
                confidence=prio_res["confidence"],
                latency_ms=prio_res.get("latency_ms", 0.0),
            )
        )

    # Persist human approval gates for sensitive or Critical actions
    for gate in pending_approvals:
        db.add(
            ApprovalRequest(
                ticket_id=ticket.id,
                requested_by_agent=gate["agent"],
                action_type=gate["action_type"],
                action_description=gate["description"],
                risk_level=gate["risk_level"],
                status="Pending",
            )
        )

    # Notifications (in-app + email)
    db.add(
        Notification(
            user_id=current_user.id,
            title=f"Ticket {ticket.ticket_number} Submitted",
            message=f"Your ticket '{ticket.title}' has been triaged ({final_category}, {final_priority}).",
            link=f"/tickets/{ticket.id}",
        )
    )
    if ticket.assigned_to:
        assignee = db.get(User, ticket.assigned_to)
        db.add(
            Notification(
                user_id=ticket.assigned_to,
                title=f"Assigned: {ticket.ticket_number}",
                message=f"New {final_priority} ticket assigned to you: {ticket.title}",
                link=f"/tickets/{ticket.id}",
            )
        )
        if assignee:
            send_email_notification(
                assignee.email,
                f"[ResolveDesk AI] New {final_priority} Incident {ticket.ticket_number}",
                f"Ticket {ticket.ticket_number}: {ticket.title}\nCategory: {final_category}\nSLA Deadline: {ticket.sla_deadline}",
            )

    if payload.sync_servicenow:
        try:
            ServiceNowClient().create_incident(ticket, db=db)
        except Exception:
            pass

    write_audit_log(
        db=db,
        user=current_user,
        action="ticket_created",
        resource_type="ticket",
        resource_id=ticket.id,
        ip_address=request.client.host if request.client else None,
        details={"ticket_number": ticket.ticket_number, "injection_flagged": injection_flagged},
    )
    db.commit()
    db.refresh(ticket)

    return {
        "ticket": _serialize_ticket(ticket, db),
        "potential_duplicates": duplicates,
        "agent_workflow": {
            "trace_id": workflow_result.get("trace_id"),
            "steps": workflow_result.get("agent_logs", []),
            "pending_approvals": pending_approvals,
            "escalation": workflow_result.get("escalation"),
            "verification": workflow_result.get("verification"),
        },
    }


@router.get("/{ticket_id}")
def get_ticket_detail(
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = _get_accessible_ticket(ticket_id, current_user, db)

    comments_q = db.query(TicketComment).filter_by(ticket_id=ticket.id)
    if current_user.role == "employee":
        comments_q = comments_q.filter(TicketComment.is_internal.is_(False))
    comments = comments_q.order_by(TicketComment.created_at.asc()).all()

    history = (
        db.query(TicketHistory)
        .filter_by(ticket_id=ticket.id)
        .order_by(TicketHistory.created_at.desc())
        .all()
    )
    agent_logs = (
        db.query(AgentExecutionLog)
        .filter_by(ticket_id=ticket.id)
        .order_by(AgentExecutionLog.step_order.asc())
        .all()
    )
    approvals = (
        db.query(ApprovalRequest)
        .filter_by(ticket_id=ticket.id)
        .order_by(ApprovalRequest.created_at.desc())
        .all()
    )

    return {
        "ticket": _serialize_ticket(ticket, db),
        "comments": [
            {
                "id": c.id,
                "author_name": c.author.name if c.author else "User",
                "author_role": c.author.role if c.author else "employee",
                "comment_text": c.comment_text,
                "is_internal": c.is_internal,
                "created_at": c.created_at.isoformat(),
            }
            for c in comments
        ],
        "history": [
            {
                "id": h.id,
                "old_status": h.old_status,
                "new_status": h.new_status,
                "activity_description": h.activity_description,
                "actor_name": h.actor.name if h.actor else "System",
                "created_at": h.created_at.isoformat(),
            }
            for h in history
        ],
        "agent_logs": [
            {
                "id": l.id,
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
            for l in agent_logs
        ],
        "approvals": [
            {
                "id": a.id,
                "requested_by_agent": a.requested_by_agent,
                "action_type": a.action_type,
                "action_description": a.action_description,
                "risk_level": a.risk_level,
                "status": a.status,
                "reviewer_notes": a.reviewer_notes,
                "created_at": a.created_at.isoformat(),
                "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
            }
            for a in approvals
        ],
    }


@router.post("/{ticket_id}/comments", status_code=status.HTTP_201_CREATED)
def add_comment(
    ticket_id: int,
    payload: TicketCommentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = _get_accessible_ticket(ticket_id, current_user, db)
    is_internal = payload.is_internal and current_user.role in ("support", "admin")
    clean_text = redact_sensitive_info(payload.comment_text.strip())

    comment = TicketComment(
        ticket_id=ticket.id,
        user_id=current_user.id,
        comment_text=clean_text,
        is_internal=is_internal,
    )
    db.add(comment)
    db.add(
        TicketHistory(
            ticket_id=ticket.id,
            changed_by=current_user.id,
            old_status=ticket.status,
            new_status=ticket.status,
            activity_description=f"{current_user.name} added a {'internal note' if is_internal else 'comment'}.",
        )
    )

    if not is_internal:
        recipients = {ticket.created_by, ticket.assigned_to} - {None, current_user.id}
        for uid in recipients:
            db.add(
                Notification(
                    user_id=uid,
                    title=f"Comment on {ticket.ticket_number}",
                    message=f"{current_user.name}: {clean_text[:100]}",
                    link=f"/tickets/{ticket.id}",
                )
            )
    db.commit()
    return {"status": "comment_added", "id": comment.id}


@router.patch("/{ticket_id}/status")
def update_ticket_status(
    ticket_id: int,
    payload: TicketStatusUpdateRequest,
    request: Request,
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    ticket = _get_accessible_ticket(ticket_id, current_user, db)
    if payload.status == "Resolved" and not (payload.resolution_notes or ticket.resolution_notes):
        raise HTTPException(status_code=400, detail="Resolution notes are required when resolving a ticket.")

    # Block resolving if there are unapproved Pending high-risk approvals
    pending_count = db.query(ApprovalRequest).filter_by(ticket_id=ticket.id, status="Pending").count()
    if payload.status in ("Resolved", "Closed") and pending_count > 0 and current_user.role != "admin":
        raise HTTPException(
            status_code=409,
            detail="Pending human approval requests must be reviewed before closing this incident.",
        )

    old_status = ticket.status
    ticket.status = payload.status
    if payload.resolution_notes:
        ticket.resolution_notes = redact_sensitive_info(payload.resolution_notes)
    if payload.status == "Resolved":
        ticket.resolved_at = datetime.now(timezone.utc)
    elif old_status == "Resolved":
        ticket.resolved_at = None

    db.add(
        TicketHistory(
            ticket_id=ticket.id,
            changed_by=current_user.id,
            old_status=old_status,
            new_status=payload.status,
            activity_description=f"Status updated from {old_status} to {payload.status} by {current_user.name}.",
        )
    )
    db.add(
        Notification(
            user_id=ticket.created_by,
            title=f"{ticket.ticket_number} is {payload.status}",
            message=f"Ticket '{ticket.title}' moved from {old_status} to {payload.status}.",
            link=f"/tickets/{ticket.id}",
        )
    )
    write_audit_log(
        db=db,
        user=current_user,
        action="ticket_status_updated",
        resource_type="ticket",
        resource_id=ticket.id,
        ip_address=request.client.host if request.client else None,
        details={"old_status": old_status, "new_status": payload.status},
    )
    if ticket.servicenow_sys_id:
        try:
            ServiceNowClient().update_incident_status(ticket, db=db)
        except Exception:
            pass
    db.commit()
    return _serialize_ticket(ticket, db)


@router.patch("/{ticket_id}/assign")
def assign_ticket(
    ticket_id: int,
    payload: TicketAssignRequest,
    current_user: User = Depends(require_roles("admin", "support")),
    db: Session = Depends(get_db),
):
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    if payload.team_id:
        team = db.get(SupportTeam, payload.team_id)
        if not team:
            raise HTTPException(status_code=404, detail="Support team not found.")
        ticket.assigned_team_id = team.id
    if payload.assigned_to:
        eng = db.get(User, payload.assigned_to)
        if not eng or eng.role not in ("support", "admin"):
            raise HTTPException(status_code=400, detail="Assignee must be an active support engineer or admin.")
        ticket.assigned_to = eng.id
        if ticket.status == "Open":
            ticket.status = "Assigned"

    db.add(
        TicketAssignment(
            ticket_id=ticket.id,
            team_id=ticket.assigned_team_id,
            assignee_id=ticket.assigned_to,
            assigned_by_id=current_user.id,
            assignment_reason=payload.reason,
            is_auto_recommended=False,
        )
    )
    db.add(
        TicketHistory(
            ticket_id=ticket.id,
            changed_by=current_user.id,
            old_status=ticket.status,
            new_status=ticket.status,
            activity_description=f"Ticket assigned by {current_user.name}: {payload.reason}",
        )
    )
    if ticket.assigned_to:
        db.add(
            Notification(
                user_id=ticket.assigned_to,
                title=f"Ticket Assigned: {ticket.ticket_number}",
                message=f"You have been assigned '{ticket.title}'.",
                link=f"/tickets/{ticket.id}",
            )
        )
    db.commit()
    return _serialize_ticket(ticket, db)


@router.patch("/{ticket_id}/priority")
def override_priority(
    ticket_id: int,
    payload: TicketPriorityOverrideRequest,
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    old_prio = ticket.priority
    ticket.priority = payload.priority
    ticket.requires_priority_review = False
    sla_pol = db.query(SLAPolicy).filter_by(priority=payload.priority).first()
    if sla_pol and ticket.created_at:
        created = ticket.created_at.replace(tzinfo=timezone.utc) if ticket.created_at.tzinfo is None else ticket.created_at
        ticket.sla_policy_id = sla_pol.id
        ticket.sla_deadline = created + timedelta(hours=sla_pol.resolution_time_hours)

    db.add(
        TicketHistory(
            ticket_id=ticket.id,
            changed_by=current_user.id,
            old_status=ticket.status,
            new_status=ticket.status,
            activity_description=f"Priority reviewed/updated from {old_prio} to {payload.priority} ({payload.reason}).",
        )
    )
    db.commit()
    return _serialize_ticket(ticket, db)


@router.post("/{ticket_id}/approvals/{approval_id}")
def review_approval(
    ticket_id: int,
    approval_id: int,
    payload: ApprovalDecisionRequest,
    request: Request,
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    approval = db.query(ApprovalRequest).filter_by(id=approval_id, ticket_id=ticket_id).first()
    if not approval:
        raise HTTPException(status_code=404, detail="Approval request not found.")
    ticket = db.get(Ticket, ticket_id)
    approval.status = payload.decision
    approval.reviewed_by_id = current_user.id
    approval.reviewer_notes = payload.reviewer_notes
    approval.reviewed_at = datetime.now(timezone.utc)

    if ticket and ticket.status == "Pending Approval":
        remaining = db.query(ApprovalRequest).filter_by(ticket_id=ticket_id, status="Pending").count()
        if remaining <= 1:  # current one being resolved
            ticket.status = "In Progress" if payload.decision == "Approved" else "Assigned"

    if ticket:
        db.add(
            TicketHistory(
                ticket_id=ticket.id,
                changed_by=current_user.id,
                old_status=ticket.status,
                new_status=ticket.status,
                activity_description=f"Human approval '{approval.action_type}' {payload.decision} by {current_user.name}.",
            )
        )
    write_audit_log(
        db=db,
        user=current_user,
        action=f"approval_{payload.decision.lower()}",
        resource_type="approval_request",
        resource_id=approval.id,
        ip_address=request.client.host if request.client else None,
        details={"ticket_id": ticket_id, "action_type": approval.action_type},
    )
    db.commit()
    return {"status": "reviewed", "decision": payload.decision, "approval_id": approval.id}


@router.post("/{ticket_id}/feedback", status_code=status.HTTP_201_CREATED)
def submit_feedback(
    ticket_id: int,
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ticket = _get_accessible_ticket(ticket_id, current_user, db)
    fb = Feedback(
        ticket_id=ticket.id,
        user_id=current_user.id,
        rating=payload.rating,
        was_ai_helpful=payload.was_ai_helpful,
        comment=redact_sensitive_info(payload.comment or ""),
    )
    db.add(fb)
    db.commit()
    return {"status": "feedback_recorded", "id": fb.id}
