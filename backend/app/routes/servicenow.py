"""
backend/app/routes/servicenow.py
--------------------------------
REST APIs for ServiceNow integration settings, manual/outbound incident sync,
inbound incident retrieval, assignment groups, category mapping, and sync logs.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.models import ServiceNowSyncLog, Ticket, User
from backend.app.schemas import ServiceNowSyncRequest
from backend.app.security import require_roles, write_audit_log
from integrations.servicenow import CATEGORY_TO_SERVICENOW_MAP, ServiceNowClient

router = APIRouter(prefix="/api/v1/servicenow", tags=["ServiceNow Integration"])


@router.get("/status")
def servicenow_status(
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    client = ServiceNowClient()
    return {
        "mode": client.mode_label,
        "is_mock_mode": client.is_mock_mode,
        "instance_configured": bool(client.settings.SERVICENOW_INSTANCE_URL),
        "category_mapping": CATEGORY_TO_SERVICENOW_MAP,
        "notice": (
            "Running in clearly labelled MOCK INTEGRATION MODE. Set SERVICENOW_MODE=live, "
            "SERVICENOW_INSTANCE_URL, SERVICENOW_USERNAME, and SERVICENOW_PASSWORD for live ServiceNow REST sync."
            if client.is_mock_mode
            else f"Live ServiceNow REST API configured for {client.settings.SERVICENOW_INSTANCE_URL}"
        ),
    }


@router.post("/sync")
def sync_ticket(
    payload: ServiceNowSyncRequest,
    request: Request,
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    ticket = db.get(Ticket, payload.ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket not found.")

    client = ServiceNowClient()
    try:
        if payload.action == "create" or not ticket.servicenow_sys_id:
            result = client.create_incident(ticket, db=db)
        else:
            result = client.update_incident_status(ticket, db=db)
        write_audit_log(
            db=db,
            user=current_user,
            action="servicenow_sync",
            resource_type="ticket",
            resource_id=ticket.id,
            ip_address=request.client.host if request.client else None,
            details={"mode": client.mode_label, "servicenow_number": ticket.servicenow_number},
        )
        db.commit()
        return {"status": "synced", "mode": client.mode_label, "result": result}
    except Exception as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=f"ServiceNow sync failed: {exc}") from exc


@router.get("/incidents")
def retrieve_incidents(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    client = ServiceNowClient()
    res = client.list_incidents(limit=limit, db=db)
    db.commit()
    return res


@router.get("/assignment-groups")
def retrieve_assignment_groups(
    current_user: User = Depends(require_roles("support", "admin")),
    db: Session = Depends(get_db),
):
    client = ServiceNowClient()
    res = client.get_assignment_groups(db=db)
    db.commit()
    return res


@router.get("/logs")
def get_sync_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles("admin", "support")),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(ServiceNowSyncLog)
        .order_by(ServiceNowSyncLog.created_at.desc())
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "ticket_id": r.ticket_id,
                "direction": r.direction,
                "action": r.action,
                "mode": r.mode,
                "servicenow_sys_id": r.servicenow_sys_id,
                "servicenow_number": r.servicenow_number,
                "status": r.status,
                "http_status": r.http_status,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }
