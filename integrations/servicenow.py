"""
integrations/servicenow.py
--------------------------
Enterprise ServiceNow Table REST API integration with:
- Create incidents (POST /api/now/table/incident)
- Retrieve incidents (GET /api/now/table/incident)
- Update incident status/priority/notes (PATCH /api/now/table/incident/{sys_id})
- Synchronize ticket details
- Retrieve assignment groups (GET /api/now/table/sys_user_group)
- Local category -> ServiceNow category/subcategory mapping
- HTTP error, timeout, and 429 rate-limit handling with exponential backoff
- Clearly labelled MOCK INTEGRATION MODE when SERVICENOW_MODE=mock or credentials are absent
- Persistent synchronization logs in `servicenow_sync_logs`
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import httpx
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.models import ServiceNowSyncLog, Ticket

CATEGORY_TO_SERVICENOW_MAP: dict[str, dict[str, str]] = {
    "Network issues": {"category": "Network", "subcategory": "VPN / Connectivity"},
    "Hardware issues": {"category": "Hardware", "subcategory": "Workstation / Peripheral"},
    "Software issues": {"category": "Software", "subcategory": "Desktop Application"},
    "Password and access issues": {"category": "Inquiry / Help", "subcategory": "Password / Access"},
    "Email issues": {"category": "Software", "subcategory": "Email / Messaging"},
    "Database issues": {"category": "Database", "subcategory": "PostgreSQL / SQL"},
    "Security incidents": {"category": "Security", "subcategory": "Incident Response"},
    "Cloud infrastructure issues": {"category": "Infrastructure", "subcategory": "Cloud / Kubernetes"},
    "Application errors": {"category": "Software", "subcategory": "Enterprise Application"},
    "Other issues": {"category": "Inquiry / Help", "subcategory": "General"},
}

LOCAL_TO_SN_STATE = {
    "Open": "1",              # New
    "Assigned": "2",          # In Progress
    "In Progress": "2",       # In Progress
    "Pending Approval": "3",  # On Hold
    "Resolved": "6",          # Resolved
    "Closed": "7",            # Closed
}

LOCAL_TO_SN_IMPACT_URGENCY = {
    "Critical": "1",
    "High": "1",
    "Medium": "2",
    "Low": "3",
}


class ServiceNowClient:
    """ServiceNow REST API client with automatic, clearly labelled Mock Mode."""

    # In-process mock incident store so mock mode behaves coherently across create/get/update
    _mock_incidents: dict[str, dict[str, Any]] = {}
    _mock_groups: list[dict[str, str]] = [
        {"sys_id": "grp-net-001", "name": "Network Operations Center", "description": "VPN, Wi-Fi, DNS, Firewall"},
        {"sys_id": "grp-sec-002", "name": "Security Operations (SOC)", "description": "Phishing, EDR, IAM Incidents"},
        {"sys_id": "grp-cld-003", "name": "Cloud & Infrastructure SRE", "description": "AWS, Kubernetes, Terraform"},
        {"sys_id": "grp-dba-004", "name": "Database Engineering", "description": "PostgreSQL, Redis, Backups"},
        {"sys_id": "grp-euc-005", "name": "End User Computing & Service Desk", "description": "Hardware, Software, Email, Access"},
    ]

    def __init__(self) -> None:
        self.settings = get_settings()

    @property
    def is_mock_mode(self) -> bool:
        return (
            self.settings.SERVICENOW_MODE.lower() != "live"
            or not self.settings.SERVICENOW_INSTANCE_URL
            or not self.settings.SERVICENOW_USERNAME
            or not self.settings.SERVICENOW_PASSWORD
        )

    @property
    def mode_label(self) -> str:
        return "mock" if self.is_mock_mode else "live"

    @staticmethod
    def map_category(local_category: str) -> dict[str, str]:
        return CATEGORY_TO_SERVICENOW_MAP.get(
            local_category, {"category": "Inquiry / Help", "subcategory": "General"}
        )

    def _request_with_retry(self, method: str, path: str, json_body: dict[str, Any] | None = None, params: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        url = f"{self.settings.SERVICENOW_INSTANCE_URL.rstrip('/')}{path}"
        auth = (self.settings.SERVICENOW_USERNAME, self.settings.SERVICENOW_PASSWORD)
        headers = {"Accept": "application/json", "Content-Type": "application/json"}

        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = httpx.request(
                    method=method,
                    url=url,
                    auth=auth,
                    headers=headers,
                    json=json_body,
                    params=params,
                    timeout=self.settings.SERVICENOW_TIMEOUT_SECONDS,
                )
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", str(2 ** attempt)))
                    time.sleep(min(retry_after, 4))
                    continue
                resp.raise_for_status()
                return resp.status_code, resp.json()
            except Exception as exc:
                last_exc = exc
                time.sleep(0.3 * (2 ** attempt))
        raise RuntimeError(f"ServiceNow API request failed after retries: {last_exc}")

    def _write_log(
        self,
        db: Session | None,
        ticket_id: int | None,
        action: str,
        direction: str,
        status: str,
        http_status: int,
        request_payload: dict[str, Any],
        response_payload: dict[str, Any],
        sys_id: str | None = None,
        number: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if db is None:
            return
        log = ServiceNowSyncLog(
            ticket_id=ticket_id,
            direction=direction,
            action=action,
            mode=self.mode_label,
            servicenow_sys_id=sys_id,
            servicenow_number=number,
            status=status,
            http_status=http_status,
            request_payload=request_payload,
            response_payload=response_payload,
            error_message=error_message,
        )
        db.add(log)

    def create_incident(self, ticket: Ticket, db: Session | None = None) -> dict[str, Any]:
        mapped = self.map_category(ticket.category_name)
        payload = {
            "short_description": ticket.title,
            "description": ticket.redacted_description or ticket.description,
            "category": mapped["category"],
            "subcategory": mapped["subcategory"],
            "impact": LOCAL_TO_SN_IMPACT_URGENCY.get(ticket.impact, "2"),
            "urgency": LOCAL_TO_SN_IMPACT_URGENCY.get(ticket.urgency, "2"),
            "state": LOCAL_TO_SN_STATE.get(ticket.status, "1"),
            "correlation_id": ticket.ticket_number,
        }

        if self.is_mock_mode:
            sys_id = ticket.servicenow_sys_id or uuid.uuid4().hex
            inc_num = ticket.servicenow_number or f"INC{100000 + ticket.id:06d}"
            record = {
                "sys_id": sys_id,
                "number": inc_num,
                **payload,
                "integration_mode": "MOCK_MODE",
                "notice": "Simulated ServiceNow incident (Mock Mode - no live instance connected).",
            }
            self._mock_incidents[sys_id] = record
            ticket.servicenow_sys_id = sys_id
            ticket.servicenow_number = inc_num
            ticket.servicenow_sync_status = "mock_synced"
            self._write_log(
                db, ticket.id, "create_incident", "outbound", "success", 201,
                payload, record, sys_id=sys_id, number=inc_num,
            )
            return record

        try:
            code, body = self._request_with_retry("POST", "/api/now/table/incident", json_body=payload)
            result = body.get("result", body)
            ticket.servicenow_sys_id = result.get("sys_id")
            ticket.servicenow_number = result.get("number")
            ticket.servicenow_sync_status = "synced"
            self._write_log(
                db, ticket.id, "create_incident", "outbound", "success", code,
                payload, result, sys_id=ticket.servicenow_sys_id, number=ticket.servicenow_number,
            )
            return {"integration_mode": "LIVE", **result}
        except Exception as exc:
            ticket.servicenow_sync_status = "error"
            self._write_log(
                db, ticket.id, "create_incident", "outbound", "failed", 502,
                payload, {}, error_message=str(exc),
            )
            raise

    def update_incident_status(self, ticket: Ticket, db: Session | None = None) -> dict[str, Any]:
        if not ticket.servicenow_sys_id:
            return self.create_incident(ticket, db=db)

        payload = {
            "state": LOCAL_TO_SN_STATE.get(ticket.status, "2"),
            "work_notes": ticket.resolution_notes or f"Status updated to {ticket.status} in ResolveDesk AI.",
        }

        if self.is_mock_mode:
            existing = self._mock_incidents.get(ticket.servicenow_sys_id, {})
            existing.update(payload)
            existing["sys_id"] = ticket.servicenow_sys_id
            existing["number"] = ticket.servicenow_number
            existing["integration_mode"] = "MOCK_MODE"
            self._mock_incidents[ticket.servicenow_sys_id] = existing
            ticket.servicenow_sync_status = "mock_synced"
            self._write_log(
                db, ticket.id, "update_incident", "outbound", "success", 200,
                payload, existing, sys_id=ticket.servicenow_sys_id, number=ticket.servicenow_number,
            )
            return existing

        try:
            code, body = self._request_with_retry(
                "PATCH",
                f"/api/now/table/incident/{ticket.servicenow_sys_id}",
                json_body=payload,
            )
            result = body.get("result", body)
            ticket.servicenow_sync_status = "synced"
            self._write_log(
                db, ticket.id, "update_incident", "outbound", "success", code,
                payload, result, sys_id=ticket.servicenow_sys_id, number=ticket.servicenow_number,
            )
            return {"integration_mode": "LIVE", **result}
        except Exception as exc:
            ticket.servicenow_sync_status = "error"
            self._write_log(
                db, ticket.id, "update_incident", "outbound", "failed", 502,
                payload, {}, sys_id=ticket.servicenow_sys_id, error_message=str(exc),
            )
            raise

    def list_incidents(self, limit: int = 20, db: Session | None = None) -> dict[str, Any]:
        if self.is_mock_mode:
            items = list(self._mock_incidents.values())[:limit]
            self._write_log(db, None, "list_incidents", "inbound", "success", 200, {"limit": limit}, {"count": len(items)})
            return {
                "mode": "mock",
                "notice": "Mock ServiceNow incidents (configure SERVICENOW_MODE=live and credentials for live instance).",
                "incidents": items,
            }

        code, body = self._request_with_retry("GET", "/api/now/table/incident", params={"sysparm_limit": limit})
        items = body.get("result", [])
        self._write_log(db, None, "list_incidents", "inbound", "success", code, {"limit": limit}, {"count": len(items)})
        return {"mode": "live", "incidents": items}

    def get_assignment_groups(self, db: Session | None = None) -> dict[str, Any]:
        if self.is_mock_mode:
            self._write_log(
                db, None, "get_assignment_groups", "inbound", "success", 200,
                {}, {"count": len(self._mock_groups)},
            )
            return {
                "mode": "mock",
                "notice": "Mock ServiceNow assignment groups.",
                "groups": self._mock_groups,
            }

        code, body = self._request_with_retry("GET", "/api/now/table/sys_user_group", params={"sysparm_limit": 50})
        groups = body.get("result", [])
        self._write_log(db, None, "get_assignment_groups", "inbound", "success", code, {}, {"count": len(groups)})
        return {"mode": "live", "groups": groups}
