"""
agents/graph.py
---------------
LangGraph 9-Agent Incident Resolution Architecture for ResolveDesk AI.

Agents implemented as graph nodes:
1. SupervisorAgent (orchestrates & finalizes workflow + human approval gates)
2. TicketUnderstandingAgent (issue extraction, affected system, urgency, impact, redaction)
3. ClassificationAgent (calls trained ML category classifier)
4. PriorityAgent (calls ML priority model + business rules + Critical human-review flag)
5. KnowledgeRetrievalAgent (queries Hybrid RAG knowledge base)
6. ResolutionAgent (synthesizes step-by-step troubleshooting grounded in KB evidence)
7. AssignmentAgent (recommends team & engineer from skills + workload)
8. VerificationAgent (verifies grounding in retrieved documents & flags sensitive actions)
9. EscalationAgent (evaluates Critical/SLA breach risk & recommends escalation)

Sensitive actions (changing permissions, restarting services, modifying infrastructure)
NEVER execute automatically and always produce ApprovalRequest records for human approval.
"""

from __future__ import annotations

import re
import time
import uuid
from typing import Any, TypedDict

from sqlalchemy.orm import Session

from agents.llm_client import LLMClient
from backend.app.security import sanitize_prompt_input
from ml.inference import (
    analyze_sentiment,
    predict_category,
    predict_priority,
    predict_sla_breach,
    recommend_assignment,
)
from rag.retriever import get_rag_service

try:
    from langgraph.graph import END, StateGraph

    HAS_LANGGRAPH = True
except ImportError:
    HAS_LANGGRAPH = False
    END = "__END__"

    class _CompiledFallbackGraph:
        def __init__(self, nodes: dict[str, Any], edges: list[tuple[str, str]], entry: str) -> None:
            self.nodes = nodes
            self.edges = dict(edges)
            self.entry = entry

        def invoke(self, state: dict[str, Any]) -> dict[str, Any]:
            current = self.entry
            while current and current != END:
                fn = self.nodes[current]
                update = fn(state)
                if isinstance(update, dict):
                    state.update(update)
                current = self.edges.get(current, END)
            return state

    class StateGraph:  # type: ignore[no-redef]
        """Compatible LangGraph StateGraph runner when langgraph package is not installed."""

        def __init__(self, _state_schema: Any) -> None:
            self.nodes: dict[str, Any] = {}
            self.edges: list[tuple[str, str]] = []
            self.entry: str = ""

        def add_node(self, name: str, fn: Any) -> None:
            self.nodes[name] = fn

        def add_edge(self, src: str, dst: str) -> None:
            self.edges.append((src, dst))

        def set_entry_point(self, name: str) -> None:
            self.entry = name

        def compile(self) -> _CompiledFallbackGraph:
            return _CompiledFallbackGraph(self.nodes, self.edges, self.entry)


SENSITIVE_ACTION_RULES: list[tuple[re.Pattern[str], str, str]] = [
    (
        re.compile(r"(?i)(permission|role|iam|admin\s+access|unlock\s+account|password\s+reset|grant\s+access|sharepoint)"),
        "permission_change",
        "Proposed permission, IAM, or account privilege modification requires human approval.",
    ),
    (
        re.compile(r"(?i)(restart\s+service|reboot|kill\s+pod|bounce|restart\s+server|flush\s+pool|failover)"),
        "service_restart",
        "Proposed production service or server restart requires human approval.",
    ),
    (
        re.compile(r"(?i)(firewall|terraform|security\s+group|delete|drop\s+table|scale\s+cluster|infrastructure|wipe|quarantine)"),
        "infrastructure_change",
        "Proposed infrastructure, firewall, or security containment change requires human approval.",
    ),
]


class IncidentWorkflowState(TypedDict, total=False):
    trace_id: str
    title: str
    description: str
    sanitized_text: str
    injection_flagged: bool
    affected_service: str
    impact: str
    urgency: str
    main_issue: str
    classification: dict[str, Any]
    priority: dict[str, Any]
    sentiment: dict[str, Any]
    sla_prediction: dict[str, Any]
    retrieved_docs: list[dict[str, Any]]
    resolution: dict[str, Any]
    assignment: dict[str, Any]
    verification: dict[str, Any]
    escalation: dict[str, Any]
    pending_approvals: list[dict[str, str]]
    agent_logs: list[dict[str, Any]]
    teams: list[dict[str, Any]]
    engineers: list[dict[str, Any]]
    db: Any


def _record_step(
    state: IncidentWorkflowState,
    agent_name: str,
    started_at: float,
    input_summary: dict[str, Any],
    output_summary: dict[str, Any],
    requires_approval: bool = False,
) -> list[dict[str, Any]]:
    logs = list(state.get("agent_logs") or [])
    logs.append(
        {
            "trace_id": state["trace_id"],
            "agent_name": agent_name,
            "step_order": len(logs) + 1,
            "status": "awaiting_approval" if requires_approval else "completed",
            "input_summary": input_summary,
            "output_summary": output_summary,
            "latency_ms": round((time.perf_counter() - started_at) * 1000.0, 2),
            "requires_human_approval": requires_approval,
        }
    )
    return logs


def supervisor_start_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    return {
        "agent_logs": _record_step(
            state,
            "SupervisorAgent (Init)",
            t0,
            {"title": state.get("title", "")[:100]},
            {"orchestrator": "langgraph" if HAS_LANGGRAPH else "langgraph-compat", "stage": "started"},
        )
    }


def ticket_understanding_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    raw_combined = f"{state.get('title', '')}. {state.get('description', '')}"
    sanitized, flagged = sanitize_prompt_input(raw_combined)
    lower = sanitized.lower()

    affected = state.get("affected_service") or "General IT"
    if affected == "General IT":
        service_hints = [
            ("vpn", "Corporate VPN"),
            ("postgres", "PostgreSQL Database"),
            ("outlook", "Microsoft Exchange / Outlook"),
            ("email", "Mail Gateway"),
            ("kubernetes", "Kubernetes / EKS"),
            ("aws", "AWS Cloud Infrastructure"),
            ("printer", "Office Print Service"),
            ("wifi", "Corporate Wi-Fi"),
            ("active directory", "Active Directory / SSO"),
            ("okta", "Identity / SSO"),
        ]
        for kw, svc in service_hints:
            if kw in lower:
                affected = svc
                break

    urgency = state.get("urgency") or (
        "Critical" if any(k in lower for k in ("production", "outage", "down", "ransomware", "locked"))
        else "High" if any(k in lower for k in ("urgent", "asap", "blocked", "cannot"))
        else "Medium"
    )
    impact = state.get("impact") or (
        "Critical" if any(k in lower for k in ("all users", "company-wide", "production", "breach"))
        else "High" if any(k in lower for k in ("department", "team", "multiple"))
        else "Medium"
    )
    main_issue = (state.get("title") or sanitized[:120]).strip()
    sentiment = analyze_sentiment(sanitized)

    out = {
        "main_issue": main_issue,
        "affected_service": affected,
        "urgency": urgency,
        "impact": impact,
        "injection_flagged": flagged,
        "sentiment_advisory": sentiment,
    }
    return {
        "sanitized_text": sanitized,
        "injection_flagged": flagged,
        "affected_service": affected,
        "urgency": urgency,
        "impact": impact,
        "main_issue": main_issue,
        "sentiment": sentiment,
        "agent_logs": _record_step(state, "TicketUnderstandingAgent", t0, {"raw_length": len(raw_combined)}, out),
    }


def classification_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    res = predict_category(state.get("title", ""), state.get("sanitized_text", ""))
    return {
        "classification": res,
        "agent_logs": _record_step(
            state,
            "ClassificationAgent",
            t0,
            {"title": state.get("title", "")[:80]},
            {
                "predicted_category": res["predicted_category"],
                "confidence": res["confidence"],
                "algorithm": res["algorithm"],
            },
        ),
    }


def priority_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    prio = predict_priority(
        title=state.get("title", ""),
        description=state.get("sanitized_text", ""),
        affected_service=state.get("affected_service", "General IT"),
        impact=state.get("impact", "Medium"),
        urgency=state.get("urgency", "Medium"),
    )
    cat = (state.get("classification") or {}).get("predicted_category", "Other issues")
    sla = predict_sla_breach(
        title=state.get("title", ""),
        description=state.get("sanitized_text", ""),
        category=cat,
        priority=prio["predicted_priority"],
        affected_service=state.get("affected_service", "General IT"),
        impact=state.get("impact", "Medium"),
        urgency=state.get("urgency", "Medium"),
    )
    return {
        "priority": prio,
        "sla_prediction": sla,
        "agent_logs": _record_step(
            state,
            "PriorityAgent",
            t0,
            {"impact": state.get("impact"), "urgency": state.get("urgency")},
            {
                "predicted_priority": prio["predicted_priority"],
                "requires_human_review": prio["requires_human_review"],
                "sla_breach_probability": sla["breach_probability"],
            },
        ),
    }


def knowledge_retrieval_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    rag = get_rag_service()
    cat = (state.get("classification") or {}).get("predicted_category")
    hits = rag.retrieve(
        query=f"{state.get('title', '')} {state.get('sanitized_text', '')}",
        db=state.get("db"),
        category_name=cat,
        top_k=3,
    )
    return {
        "retrieved_docs": hits,
        "agent_logs": _record_step(
            state,
            "KnowledgeRetrievalAgent",
            t0,
            {"category_filter": cat},
            {"hits_count": len(hits), "citations": [h["citation"] for h in hits]},
        ),
    }


def resolution_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    hits = state.get("retrieved_docs") or []
    cat = (state.get("classification") or {}).get("predicted_category", "Other issues")

    if hits:
        evidence_lines = "\n".join(
            f"- {h['citation']}: {h['chunk_text'][:260]}" for h in hits
        )
        fallback_solution = (
            f"Based on retrieved ResolveDesk Knowledge Base evidence for {cat}:\n"
            f"1. Verify affected system ({state.get('affected_service', 'General IT')}) status and reproduce the symptom.\n"
            f"2. Apply documented remediation from {hits[0]['citation']}:\n"
            f"   {hits[0]['chunk_text'][:320]}\n"
            f"3. Confirm issue resolution with the requester and document outcome.\n\n"
            f"Citations: {', '.join(h['citation'] for h in hits)}"
        )
    else:
        evidence_lines = "No matching KB documents found."
        fallback_solution = (
            f"No exact KB runbook matched for {cat}. Recommended safe triage:\n"
            f"1. Collect error logs, timestamps, and affected scope for {state.get('affected_service', 'General IT')}.\n"
            "2. Escalate to the assigned specialist team for root-cause diagnostics."
        )

    llm = LLMClient()
    llm_res = llm.generate(
        system_prompt=(
            "You are ResolveDesk AI Resolution Agent. Provide concise, numbered troubleshooting steps "
            "strictly grounded in the supplied KB citations. Never suggest unverified destructive commands."
        ),
        user_prompt=(
            f"Ticket: {state.get('title')}\nDetails: {state.get('sanitized_text')}\n"
            f"Evidence:\n{evidence_lines}"
        ),
        fallback_text=fallback_solution,
    )

    out = {
        "recommended_steps": llm_res["text"],
        "provider": llm_res["provider"],
        "citations": [h["citation"] for h in hits],
    }
    return {
        "resolution": out,
        "agent_logs": _record_step(
            state,
            "ResolutionAgent",
            t0,
            {"evidence_count": len(hits)},
            {"provider": llm_res["provider"], "citations_used": len(hits)},
        ),
    }


def assignment_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    cat = (state.get("classification") or {}).get("predicted_category", "Other issues")
    rec = recommend_assignment(
        category=cat,
        teams=state.get("teams") or [],
        engineers=state.get("engineers") or [],
    )
    return {
        "assignment": rec,
        "agent_logs": _record_step(
            state,
            "AssignmentAgent",
            t0,
            {"category": cat},
            {
                "recommended_team": rec["recommended_team_name"],
                "recommended_engineer": rec["recommended_engineer_name"],
            },
        ),
    }


def verification_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    hits = state.get("retrieved_docs") or []
    rec_text = (state.get("resolution") or {}).get("recommended_steps", "")
    combined_context = " ".join(h["chunk_text"] for h in hits).lower()

    rec_words = {w for w in re.findall(r"[a-z0-9_]{4,}", rec_text.lower())}
    ctx_words = {w for w in re.findall(r"[a-z0-9_]{4,}", combined_context)}
    overlap_ratio = len(rec_words & ctx_words) / max(len(rec_words), 1) if hits else 0.0
    is_grounded = bool(hits) and overlap_ratio >= 0.18

    # Check for sensitive actions requiring human approval
    combined_for_safety = f"{state.get('sanitized_text', '')} {rec_text}"
    approvals: list[dict[str, str]] = []
    for pattern, action_type, desc in SENSITIVE_ACTION_RULES:
        if pattern.search(combined_for_safety):
            approvals.append(
                {
                    "agent": "VerificationAgent",
                    "action_type": action_type,
                    "description": desc,
                    "risk_level": "High",
                }
            )

    verification_out = {
        "is_grounded": is_grounded,
        "grounding_overlap_score": round(overlap_ratio, 4),
        "citations_verified": len(hits),
        "sensitive_actions_detected": len(approvals),
        "auto_execution_blocked": len(approvals) > 0,
    }
    return {
        "verification": verification_out,
        "pending_approvals": approvals,
        "agent_logs": _record_step(
            state,
            "VerificationAgent",
            t0,
            {"citations": len(hits)},
            verification_out,
            requires_approval=len(approvals) > 0,
        ),
    }


def escalation_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    prio = (state.get("priority") or {}).get("predicted_priority", "Medium")
    sla_prob = (state.get("sla_prediction") or {}).get("breach_probability", 0.0)
    is_grounded = (state.get("verification") or {}).get("is_grounded", False)

    reasons = []
    if prio == "Critical":
        reasons.append("Critical incident priority requires Tier-2/Management review.")
    if sla_prob >= 0.65:
        reasons.append(f"High predicted SLA breach probability ({sla_prob:.0%}).")
    if not is_grounded:
        reasons.append("No high-confidence KB documentation verified; specialist review advised.")

    should_escalate = prio == "Critical" or sla_prob >= 0.65
    approvals = list(state.get("pending_approvals") or [])
    if prio == "Critical":
        approvals.append(
            {
                "agent": "EscalationAgent",
                "action_type": "critical_escalation",
                "description": "Critical priority assignment/escalation requires human supervisor approval.",
                "risk_level": "Critical",
            }
        )

    out = {
        "should_escalate": should_escalate,
        "escalation_tier": "Tier-3 / Incident Commander" if prio == "Critical" else "Tier-2 Specialist" if should_escalate else "Tier-1 Standard",
        "reasons": reasons,
    }
    return {
        "escalation": out,
        "pending_approvals": approvals,
        "agent_logs": _record_step(
            state,
            "EscalationAgent",
            t0,
            {"priority": prio, "sla_breach_prob": sla_prob},
            out,
            requires_approval=prio == "Critical",
        ),
    }


def supervisor_finalize_node(state: IncidentWorkflowState) -> dict[str, Any]:
    t0 = time.perf_counter()
    approvals = state.get("pending_approvals") or []
    summary = {
        "workflow_status": "pending_human_approval" if approvals else "completed",
        "approval_gates_triggered": len(approvals),
        "recommended_category": (state.get("classification") or {}).get("predicted_category"),
        "recommended_priority": (state.get("priority") or {}).get("predicted_priority"),
        "recommended_team": (state.get("assignment") or {}).get("recommended_team_name"),
    }
    return {
        "agent_logs": _record_step(
            state,
            "SupervisorAgent (Finalize)",
            t0,
            {"total_prior_steps": len(state.get("agent_logs") or [])},
            summary,
            requires_approval=len(approvals) > 0,
        )
    }


def build_incident_graph():
    graph = StateGraph(IncidentWorkflowState)
    graph.add_node("supervisor_start", supervisor_start_node)
    graph.add_node("ticket_understanding", ticket_understanding_node)
    graph.add_node("classification", classification_node)
    graph.add_node("priority", priority_node)
    graph.add_node("knowledge_retrieval", knowledge_retrieval_node)
    graph.add_node("resolution", resolution_node)
    graph.add_node("assignment", assignment_node)
    graph.add_node("verification", verification_node)
    graph.add_node("escalation", escalation_node)
    graph.add_node("supervisor_finalize", supervisor_finalize_node)

    graph.set_entry_point("supervisor_start")
    graph.add_edge("supervisor_start", "ticket_understanding")
    graph.add_edge("ticket_understanding", "classification")
    graph.add_edge("classification", "priority")
    graph.add_edge("priority", "knowledge_retrieval")
    graph.add_edge("knowledge_retrieval", "resolution")
    graph.add_edge("resolution", "assignment")
    graph.add_edge("assignment", "verification")
    graph.add_edge("verification", "escalation")
    graph.add_edge("escalation", "supervisor_finalize")
    graph.add_edge("supervisor_finalize", END)
    return graph.compile()


_COMPILED_GRAPH = build_incident_graph()


def run_incident_workflow(
    title: str,
    description: str,
    affected_service: str = "General IT",
    impact: str = "Medium",
    urgency: str = "Medium",
    teams: list[dict[str, Any]] | None = None,
    engineers: list[dict[str, Any]] | None = None,
    db: Session | None = None,
) -> IncidentWorkflowState:
    """Execute the full 9-agent LangGraph incident triage & resolution workflow."""
    initial_state: IncidentWorkflowState = {
        "trace_id": str(uuid.uuid4()),
        "title": title,
        "description": description,
        "affected_service": affected_service,
        "impact": impact,
        "urgency": urgency,
        "teams": teams or [],
        "engineers": engineers or [],
        "db": db,
        "agent_logs": [],
        "pending_approvals": [],
    }
    result = _COMPILED_GRAPH.invoke(initial_state)
    result.pop("db", None)
    return result
