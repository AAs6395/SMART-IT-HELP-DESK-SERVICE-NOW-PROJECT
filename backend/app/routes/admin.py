"""
backend/app/routes/admin.py
---------------------------
Admin & Governance APIs:
- User management (list, create, update role/team/status)
- Support teams management
- Ticket categories management
- SLA policies viewer
- Audit logs viewer
- In-app notifications
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import (
    AuditLog,
    Notification,
    Role,
    SLAPolicy,
    SupportTeam,
    TicketCategory,
    User,
)
from backend.app.schemas import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    CategoryCreateRequest,
    SupportTeamCreateRequest,
    UserSummary,
)
from backend.app.security import get_current_user, hash_password, require_roles, write_audit_log

router = APIRouter(prefix="/api/v1", tags=["Administration & Governance"])


@router.get("/admin/users")
def list_users(
    current_user: User = Depends(require_roles("admin", "support")),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return {"items": [UserSummary.model_validate(u) for u in users]}


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminCreateUserRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    if db.query(User).filter(func.lower(User.email) == email).first():
        raise HTTPException(status_code=400, detail="Email already exists.")
    role_obj = db.query(Role).filter_by(name=payload.role).first()
    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        role_id=role_obj.id if role_obj else None,
        department=payload.department,
        team_id=payload.team_id,
        skills=payload.skills,
        is_active=True,
    )
    db.add(user)
    db.flush()
    write_audit_log(
        db=db,
        user=current_user,
        action="admin_user_created",
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
        details={"email": email, "role": payload.role},
    )
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)


@router.patch("/admin/users/{user_id}")
def update_user(
    user_id: int,
    payload: AdminUpdateUserRequest,
    request: Request,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.role is not None:
        role_obj = db.query(Role).filter_by(name=payload.role).first()
        user.role = payload.role
        user.role_id = role_obj.id if role_obj else user.role_id
    if payload.team_id is not None:
        user.team_id = payload.team_id
    if payload.department is not None:
        user.department = payload.department
    if payload.skills is not None:
        user.skills = payload.skills
    if payload.is_active is not None:
        if user.id == current_user.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="Cannot deactivate your own admin account.")
        user.is_active = payload.is_active

    write_audit_log(
        db=db,
        user=current_user,
        action="admin_user_updated",
        resource_type="user",
        resource_id=user.id,
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)
    return UserSummary.model_validate(user)


@router.get("/admin/teams")
def list_teams(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    teams = db.query(SupportTeam).order_by(SupportTeam.name).all()
    return {
        "items": [
            {
                "id": t.id,
                "name": t.name,
                "specialization": t.specialization,
                "skills": t.skills,
                "servicenow_group_name": t.servicenow_group_name,
                "max_capacity": t.max_capacity,
                "is_active": t.is_active,
            }
            for t in teams
        ]
    }


@router.post("/admin/teams", status_code=status.HTTP_201_CREATED)
def create_team(
    payload: SupportTeamCreateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if db.query(SupportTeam).filter_by(name=payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="Team already exists.")
    team = SupportTeam(
        name=payload.name.strip(),
        specialization=payload.specialization.strip(),
        skills=payload.skills,
        servicenow_group_name=payload.servicenow_group_name,
        max_capacity=payload.max_capacity,
    )
    db.add(team)
    db.commit()
    db.refresh(team)
    return {"id": team.id, "name": team.name}


@router.get("/categories")
def list_categories(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cats = db.query(TicketCategory).order_by(TicketCategory.name).all()
    return {
        "items": [
            {
                "id": c.id,
                "name": c.name,
                "description": c.description,
                "servicenow_category": c.servicenow_category,
                "servicenow_subcategory": c.servicenow_subcategory,
                "default_team_id": c.default_team_id,
            }
            for c in cats
        ]
    }


@router.post("/admin/categories", status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreateRequest,
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    if db.query(TicketCategory).filter_by(name=payload.name.strip()).first():
        raise HTTPException(status_code=400, detail="Category already exists.")
    cat = TicketCategory(
        name=payload.name.strip(),
        description=payload.description.strip(),
        servicenow_category=payload.servicenow_category,
        servicenow_subcategory=payload.servicenow_subcategory,
        default_team_id=payload.default_team_id,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return {"id": cat.id, "name": cat.name}


@router.get("/admin/sla-policies")
def list_sla_policies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(SLAPolicy).all()
    return {
        "items": [
            {
                "id": p.id,
                "priority": p.priority,
                "response_time_minutes": p.response_time_minutes,
                "resolution_time_hours": p.resolution_time_hours,
                "escalation_threshold_pct": p.escalation_threshold_pct,
                "description": p.description,
            }
            for p in rows
        ]
    }


@router.get("/admin/audit-logs")
def list_audit_logs(
    action: str = Query(default=""),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if action.strip():
        query = query.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    logs = query.order_by(AuditLog.created_at.desc()).limit(limit).all()
    return {
        "items": [
            {
                "id": l.id,
                "user_id": l.user_id,
                "user_email": l.user_email,
                "action": l.action,
                "resource_type": l.resource_type,
                "resource_id": l.resource_id,
                "ip_address": l.ip_address,
                "status": l.status,
                "details": l.details,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ]
    }


@router.get("/notifications")
def list_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = (
        db.query(Notification)
        .filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(30)
        .all()
    )
    unread_count = sum(1 for n in items if not n.is_read)
    return {
        "unread_count": unread_count,
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "link": n.link,
                "is_read": n.is_read,
                "created_at": n.created_at.isoformat(),
            }
            for n in items
        ],
    }


@router.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notif = db.query(Notification).filter_by(id=notification_id, user_id=current_user.id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found.")
    notif.is_read = True
    db.commit()
    return {"status": "read"}
