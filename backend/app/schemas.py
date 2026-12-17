"""
backend/app/schemas.py
----------------------
Pydantic v2 validation & serialization schemas for ResolveDesk AI REST APIs.
"""

from __future__ import annotations

from datetime import datetime
import re
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def _validate_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format")
    return cleaned


EmailAddress = Annotated[str, AfterValidator(_validate_email)]


# ---------------------------------------------------------------------------
# Auth & Users
# ---------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    email: EmailAddress
    password: str = Field(..., min_length=6, max_length=128)
    department: str | None = Field(default="General", max_length=100)
    phone: str | None = Field(default=None, max_length=40)


class LoginRequest(BaseModel):
    email: EmailAddress
    password: str = Field(..., min_length=1)


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: str
    department: str | None = None
    phone: str | None = None
    team_id: int | None = None
    skills: list[str] = []
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserSummary


class AdminCreateUserRequest(BaseModel):
    name: str = Field(..., min_length=3, max_length=120)
    email: EmailAddress
    password: str = Field(..., min_length=6, max_length=128)
    role: str = Field(..., pattern="^(employee|support|admin)$")
    department: str | None = "IT Operations"
    team_id: int | None = None
    skills: list[str] = []


class AdminUpdateUserRequest(BaseModel):
    role: str | None = Field(default=None, pattern="^(employee|support|admin)$")
    team_id: int | None = None
    department: str | None = None
    skills: list[str] | None = None
    is_active: bool | None = None


# ---------------------------------------------------------------------------
# Tickets & Workflow
# ---------------------------------------------------------------------------
class TicketCreateRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    category_name: str | None = None
    priority: str | None = Field(default=None, pattern="^(Low|Medium|High|Critical)$")
    affected_service: str = Field(default="General IT", max_length=120)
    impact: str = Field(default="Medium", pattern="^(Low|Medium|High|Critical)$")
    urgency: str = Field(default="Medium", pattern="^(Low|Medium|High|Critical)$")
    run_ai_triage: bool = True
    sync_servicenow: bool = False


class TicketStatusUpdateRequest(BaseModel):
    status: str = Field(..., pattern="^(Open|Assigned|In Progress|Pending Approval|Resolved|Closed)$")
    resolution_notes: str | None = None


class TicketAssignRequest(BaseModel):
    team_id: int | None = None
    assigned_to: int | None = None
    reason: str = "Manual assignment"


class TicketPriorityOverrideRequest(BaseModel):
    priority: str = Field(..., pattern="^(Low|Medium|High|Critical)$")
    reason: str = Field(default="Human review priority decision", max_length=255)


class TicketCommentRequest(BaseModel):
    comment_text: str = Field(..., min_length=2, max_length=2000)
    is_internal: bool = False


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(..., pattern="^(Approved|Rejected)$")
    reviewer_notes: str = Field(default="", max_length=1000)


class FeedbackRequest(BaseModel):
    ticket_id: int | None = None
    rating: int = Field(..., ge=1, le=5)
    was_ai_helpful: bool = True
    comment: str | None = Field(default=None, max_length=1000)


# ---------------------------------------------------------------------------
# ML & AI Endpoints
# ---------------------------------------------------------------------------
class MLPredictRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(..., min_length=5, max_length=5000)
    affected_service: str = "General IT"
    impact: str = Field(default="Medium", pattern="^(Low|Medium|High|Critical)$")
    urgency: str = Field(default="Medium", pattern="^(Low|Medium|High|Critical)$")


class DuplicateCheckRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    description: str = Field(default="", max_length=5000)
    threshold: float = Field(default=0.38, ge=0.1, le=0.95)


class ChatbotRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=2000)
    category_filter: str | None = None
    ticket_id: int | None = None


class AgentRunRequest(BaseModel):
    ticket_id: int | None = None
    title: str = Field(..., min_length=5, max_length=200)
    description: str = Field(..., min_length=10, max_length=5000)
    affected_service: str = "General IT"
    impact: str = "Medium"
    urgency: str = "Medium"


# ---------------------------------------------------------------------------
# Knowledge Base & Admin
# ---------------------------------------------------------------------------
class KnowledgeArticleCreateRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=220)
    category_name: str = Field(..., min_length=3, max_length=100)
    doc_type: str = Field(
        default="troubleshooting_guide",
        pattern="^(incident_resolution|troubleshooting_guide|faq|it_policy|technical_doc|sop)$",
    )
    keywords: str = ""
    content: str = Field(..., min_length=20)
    source_reference: str = "Internal IT KB"


class CategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    description: str = ""
    servicenow_category: str = "Inquiry / Help"
    servicenow_subcategory: str = "General"
    default_team_id: int | None = None


class SupportTeamCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    specialization: str = Field(..., min_length=2, max_length=120)
    skills: list[str] = []
    servicenow_group_name: str | None = None
    max_capacity: int = Field(default=25, ge=1, le=200)


class ServiceNowSyncRequest(BaseModel):
    ticket_id: int
    action: str = Field(default="sync", pattern="^(create|update|sync)$")
