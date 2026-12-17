"""
backend/app/seed.py
-------------------
Initializes roles, support teams, 10 enterprise categories, SLA policies,
demo user accounts (preserving existing repo credentials), enterprise RAG
knowledge articles (SOPs, FAQs, policies, resolutions, tech docs), model
registry metadata, and initial demonstration tickets.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from backend.app.models import (
    ENTERPRISE_CATEGORIES,
    KnowledgeArticle,
    ModelVersion,
    Notification,
    Role,
    SLAPolicy,
    SupportTeam,
    Ticket,
    TicketCategory,
    TicketComment,
    TicketHistory,
    User,
)
from backend.app.security import hash_password, redact_sensitive_info
from integrations.servicenow import CATEGORY_TO_SERVICENOW_MAP
from rag.retriever import get_rag_service


def seed_database(db: Session, index_rag: bool = True) -> None:
    """Idempotent seed routine for ResolveDesk AI."""
    # 1. Roles
    roles_spec = [
        ("employee", "Standard employee: create tickets, chat with AI, view own tickets", {"tickets:create": True, "tickets:read_own": True}),
        ("support", "Support engineer: manage assigned tickets, approve AI steps, author KB", {"tickets:manage_assigned": True, "kb:write": True}),
        ("admin", "Administrator: full governance, teams, SLA, ML & ServiceNow settings", {"*": True}),
    ]
    role_map: dict[str, Role] = {}
    for r_name, r_desc, perms in roles_spec:
        role = db.query(Role).filter_by(name=r_name).first()
        if not role:
            role = Role(name=r_name, description=r_desc, permissions=perms)
            db.add(role)
            db.flush()
        role_map[r_name] = role

    # 2. Support Teams
    teams_spec = [
        ("Network Operations Center", "Network issues", ["vpn", "wifi", "dns", "firewall", "mpls", "network"], "Network Operations Center"),
        ("Security Operations (SOC)", "Security incidents", ["phishing", "siem", "edr", "ransomware", "ssl", "security"], "Security Operations (SOC)"),
        ("Cloud & Infrastructure SRE", "Cloud infrastructure issues", ["aws", "kubernetes", "docker", "terraform", "azure", "cloud"], "Cloud & Infrastructure SRE"),
        ("Database Engineering", "Database issues", ["postgresql", "sql", "redis", "mongodb", "backup", "database"], "Database Engineering"),
        ("End User Computing & Service Desk", "Hardware issues, Software issues, Email issues, Password and access issues, Application errors, Other issues", ["hardware", "software", "outlook", "password", "mfa", "application", "other"], "End User Computing & Service Desk"),
    ]
    team_map: dict[str, SupportTeam] = {}
    for t_name, spec, skills, sn_group in teams_spec:
        team = db.query(SupportTeam).filter_by(name=t_name).first()
        if not team:
            team = SupportTeam(
                name=t_name,
                specialization=spec,
                skills=skills,
                servicenow_group_name=sn_group,
                max_capacity=25,
            )
            db.add(team)
            db.flush()
        team_map[t_name] = team

    # 3. Categories (10 ML categories)
    cat_team_defaults = {
        "Network issues": "Network Operations Center",
        "Security incidents": "Security Operations (SOC)",
        "Cloud infrastructure issues": "Cloud & Infrastructure SRE",
        "Database issues": "Database Engineering",
    }
    cat_map: dict[str, TicketCategory] = {}
    for cat_name in ENTERPRISE_CATEGORIES:
        cat = db.query(TicketCategory).filter_by(name=cat_name).first()
        if not cat:
            sn_map = CATEGORY_TO_SERVICENOW_MAP.get(cat_name, {"category": "Inquiry / Help", "subcategory": "General"})
            def_team_name = cat_team_defaults.get(cat_name, "End User Computing & Service Desk")
            cat = TicketCategory(
                name=cat_name,
                description=f"Enterprise ITSM category for {cat_name.lower()}",
                servicenow_category=sn_map["category"],
                servicenow_subcategory=sn_map["subcategory"],
                default_team_id=team_map[def_team_name].id,
            )
            db.add(cat)
            db.flush()
        cat_map[cat_name] = cat

    # 4. SLA Policies
    sla_spec = [
        ("Critical", 15, 4, 75, "Production outage or active security incident (4h resolution)"),
        ("High", 30, 8, 75, "High-impact incident blocking team productivity (8h resolution)"),
        ("Medium", 120, 24, 80, "Standard single-user disruption (24h resolution)"),
        ("Low", 240, 48, 85, "Non-urgent request or minor issue (48h resolution)"),
    ]
    sla_map: dict[str, SLAPolicy] = {}
    for prio, resp_m, res_h, esc_pct, desc in sla_spec:
        pol = db.query(SLAPolicy).filter_by(priority=prio).first()
        if not pol:
            pol = SLAPolicy(
                priority=prio,
                response_time_minutes=resp_m,
                resolution_time_hours=res_h,
                escalation_threshold_pct=esc_pct,
                description=desc,
            )
            db.add(pol)
            db.flush()
        sla_map[prio] = pol

    # 5. Demo Users (preserving existing credentials)
    demo_users = [
        ("System Administrator", "admin@helpdesk.com", "Admin@123", "admin", "IT Department", None, ["governance", "escalation"]),
        ("Sam Support", "support@helpdesk.com", "Support@123", "support", "IT Support", "End User Computing & Service Desk", ["hardware", "software", "password", "email"]),
        ("Maria Lopez", "maria@helpdesk.com", "Demo@123", "support", "Network Engineering", "Network Operations Center", ["vpn", "wifi", "dns", "firewall"]),
        ("David Chen", "david@helpdesk.com", "Demo@123", "support", "Cloud & DB SRE", "Cloud & Infrastructure SRE", ["aws", "kubernetes", "postgresql", "redis"]),
        ("Elena Vance", "elena@helpdesk.com", "Demo@123", "support", "Security Ops", "Security Operations (SOC)", ["phishing", "siem", "edr", "security"]),
        ("Umar Employee", "user@helpdesk.com", "User@123", "employee", "Accounts", None, []),
        ("Ayesha Khan", "ayesha@helpdesk.com", "Demo@123", "employee", "Finance", None, []),
        ("Priya Sharma", "priya@helpdesk.com", "Demo@123", "employee", "Engineering", None, []),
    ]
    user_map: dict[str, User] = {}
    for name, email, raw_pw, role_name, dept, team_name, skills in demo_users:
        u = db.query(User).filter_by(email=email).first()
        if not u:
            u = User(
                name=name,
                email=email,
                password_hash=hash_password(raw_pw),
                role=role_name,
                role_id=role_map[role_name].id,
                team_id=team_map[team_name].id if team_name else None,
                department=dept,
                skills=skills,
                is_active=True,
            )
            db.add(u)
            db.flush()
        user_map[email] = u

    # 6. Enterprise Knowledge Base (all 6 required document types)
    kb_articles_spec = [
        (
            "Corporate VPN Drops and Gateway Timeout Troubleshooting Guide",
            "Network issues",
            "troubleshooting_guide",
            "vpn, disconnect, timeout, udp, dns, remote",
            "SOP-NET-01",
            "Step 1: Verify local ISP stability and disable conflicting consumer VPNs. Step 2: Switch the corporate VPN client transport from UDP 443 to TCP fallback if hotel/public Wi-Fi blocks UDP. Step 3: Flush local DNS cache (ipconfig /flushdns on Windows or dscacheutil -flushcache on macOS) and verify internal DNS servers 10.10.0.10/11 are reachable. Step 4: Re-authenticate SSO session and test internal intranet connectivity.",
        ),
        (
            "Active Directory Account Lockout & MFA Reset SOP",
            "Password and access issues",
            "sop",
            "active directory, lockout, password, mfa, okta, sso",
            "SOP-IAM-04",
            "Standard Operating Procedure: 1. Confirm user identity via secondary corporate channel. 2. Check Windows Credential Manager and mobile mail profiles for stale cached passwords causing repeated 15-minute lockouts. 3. Submit human-approved AD unlock request (requires Support Engineer/Admin approval). 4. Issue temporary MFA enrollment link if the employee changed phones.",
        ),
        (
            "PostgreSQL Connection Pool Exhaustion Incident Resolution",
            "Database issues",
            "incident_resolution",
            "postgresql, connection pool, pgbouncer, fatal, superuser, idle",
            "INC-DB-2025-114",
            "Resolved Root Cause: Unclosed idle-in-transaction connections saturated max_connections=200. Immediate Mitigation: Route service traffic through PgBouncer transaction pooling on port 6432, terminate idle-in-transaction sessions older than 10 minutes after team lead approval, and increase statement_timeout to prevent runaway queries.",
        ),
        (
            "Phishing & Credential Compromise Incident Response Policy",
            "Security incidents",
            "it_policy",
            "phishing, security, soc, quarantine, suspicious email, malware",
            "POL-SEC-09",
            "Mandatory Enterprise Security Policy: Any employee reporting a suspected phishing link must NOT click attachments or forward raw credentials. Security Operations (SOC) must inspect SPF/DKIM/DMARC headers, quarantine matching message IDs across Exchange, revoke active SSO refresh tokens if credentials were entered, and require human incident-commander approval before endpoint isolation.",
        ),
        (
            "Kubernetes CrashLoopBackOff and OOMKilled Diagnostic Runbook",
            "Cloud infrastructure issues",
            "technical_doc",
            "kubernetes, crashloopbackoff, oomkilled, exit 137, pods, eks",
            "DOC-SRE-12",
            "Technical Diagnostics: Run kubectl describe pod <pod> to confirm OOMKilled (Exit Code 137) vs application crash. Inspect kubectl logs --previous for stack traces. Verify container memory limits in Helm values and validate JVM/Node heap flags. Any production deployment rollback or cluster autoscaler change requires human SRE approval.",
        ),
        (
            "Outlook Connectivity, Autodiscover, and SPF Bounce Troubleshooting",
            "Email issues",
            "troubleshooting_guide",
            "outlook, email, spf, 550, exchange, autodiscover, mailbox",
            "KB-MSG-07",
            "1. Test webmail (OWA) to isolate client vs Exchange server fault. 2. Recreate corrupted Outlook OST/profile via Control Panel -> Mail -> Show Profiles. 3. For 550 5.7.1 SPF rejection bounces, verify sending domain SPF TXT record includes the corporate relay IP and check mail gateway queue.",
        ),
        (
            "Laptop Power, Battery Swelling, and Hardware Replacement FAQ",
            "Hardware issues",
            "faq",
            "laptop, battery, swollen, power, monitor, printer, dock",
            "FAQ-HW-03",
            "Frequently Asked Questions: If a laptop battery is swollen or chassis is lifting, power off the device immediately, stop charging, and bring it to IT Hardware Desk for safe quarantine and warranty swap. For external monitor flickering on USB-C docks, update Thunderbolt firmware and test with a certified 4K HDMI/DP cable.",
        ),
        (
            "Enterprise Application HTTP 500 & 504 Gateway Timeout Guide",
            "Application errors",
            "troubleshooting_guide",
            "http 500, 504, hr portal, crm, timeout, nullpointer, csrf",
            "KB-APP-15",
            "Capture correlation X-Request-ID from browser network tab and check application pod logs. HTTP 504 indicates upstream API or DB query timeout exceeding ALB 60s threshold. Clear stale session cookies for CSRF 403 errors and escalate unhandled 500 stack traces to Application Engineering.",
        ),
        (
            "Microsoft 365 & Licensed Software Installation Policy",
            "Software issues",
            "it_policy",
            "office, excel, license, activation, adobe, install, admin rights",
            "POL-SW-02",
            "All commercial software licenses (Microsoft 365, Adobe Acrobat Pro, SPSS, AutoCAD) must be provisioned via the Self-Service Software Portal after manager cost-center approval. For Microsoft Office activation errors after Windows updates, run ospp.vbs /act or sign out and back into Work/School account.",
        ),
        (
            "Employee IT Onboarding & Workplace Facilities Request FAQ",
            "Other issues",
            "faq",
            "onboarding, new hire, badge, keycard, desk move, town hall",
            "FAQ-GEN-01",
            "New hire laptop kits and smart keycard badges require ticket submission at least 3 business days prior to start date. Lost building badges are deactivated immediately at Security Desk and re-issued upon manager verification.",
        ),
    ]
    if db.query(KnowledgeArticle).count() == 0:
        for title, cat_name, doc_type, keywords, src_ref, content in kb_articles_spec:
            db.add(
                KnowledgeArticle(
                    title=title,
                    category_name=cat_name,
                    doc_type=doc_type,
                    keywords=keywords,
                    content=content,
                    source_reference=src_ref,
                    author_id=user_map["admin@helpdesk.com"].id,
                    views=25,
                    helpful_count=6,
                )
            )
        db.flush()

    # 7. Model Versions from ml/artifacts/model_registry.json
    registry_path = Path(__file__).resolve().parent.parent / "ml" / "artifacts" / "model_registry.json"
    if registry_path.exists() and db.query(ModelVersion).count() == 0:
        try:
            reg_items = json.loads(registry_path.read_text(encoding="utf-8"))
            for item in reg_items:
                db.add(
                    ModelVersion(
                        model_name=item["model_name"],
                        algorithm=item["algorithm"],
                        version=item["version"],
                        artifact_path=item["artifact_path"],
                        metrics=item.get("metrics", {}),
                        is_active=True,
                    )
                )
            db.flush()
        except Exception:
            pass

    # 8. Seed initial tickets if empty
    if db.query(Ticket).count() == 0:
        now = datetime.now(timezone.utc)
        sample_tickets = [
            ("TKT-1001", "Corporate VPN disconnects every 10 minutes", "Corporate VPN client drops connection every 10 minutes with gateway timeout errors while working remotely.", "Network issues", "High", "Open", "Corporate VPN", "High", "High", "user@helpdesk.com", None, "Network Operations Center", 3, None),
            ("TKT-1002", "PostgreSQL production connection pool exhausted", "Order microservice logs FATAL remaining connection slots reserved for superuser.", "Database issues", "Critical", "In Progress", "PostgreSQL Primary", "Critical", "Critical", "priya@helpdesk.com", "david@helpdesk.com", "Database Engineering", 2, None),
            ("TKT-1003", "Active Directory account locked out after password reset", "My Windows domain account locks out every 15 minutes after password change and MFA fails.", "Password and access issues", "High", "Assigned", "Active Directory", "High", "High", "ayesha@helpdesk.com", "support@helpdesk.com", "End User Computing & Service Desk", 12, None),
            ("TKT-1004", "Suspected phishing email with fake payroll link", "Multiple finance staff received an urgent payroll update email linking to an external lookalike login site.", "Security incidents", "Critical", "Pending Approval", "Email Security", "Critical", "Critical", "ayesha@helpdesk.com", "elena@helpdesk.com", "Security Operations (SOC)", 1, None),
            ("TKT-1005", "Outlook not receiving external emails since morning", "Outlook desktop stays stuck on Trying to connect while webmail shows new emails.", "Email issues", "Medium", "Resolved", "Microsoft Exchange", "Medium", "Medium", "user@helpdesk.com", "support@helpdesk.com", "End User Computing & Service Desk", 36, "Recreated Outlook OST profile and cleared stale Autodiscover cache."),
            ("TKT-1006", "Kubernetes payment pods stuck in CrashLoopBackOff", "Payment pods in EKS restart repeatedly with OOMKilled exit code 137 after release v2.4.", "Cloud infrastructure issues", "Critical", "In Progress", "EKS Cluster", "Critical", "High", "priya@helpdesk.com", "david@helpdesk.com", "Cloud & Infrastructure SRE", 5, None),
            ("TKT-1007", "Microsoft Excel crashes opening macro workbook", "Excel 365 freezes and crashes with VBE7.DLL fault on quarterly budget macro workbook.", "Software issues", "Medium", "Resolved", "Microsoft 365", "Medium", "Medium", "user@helpdesk.com", "support@helpdesk.com", "End User Computing & Service Desk", 72, "Repaired Office 365 installation and trusted macro template directory."),
            ("TKT-1008", "Laptop battery swollen and trackpad lifting", "Workstation laptop battery is bulging under the trackpad and only holds 10 minutes of charge.", "Hardware issues", "High", "Assigned", "Workstation Laptop", "High", "High", "ayesha@helpdesk.com", "support@helpdesk.com", "End User Computing & Service Desk", 18, None),
        ]
        for (
            num, title, desc, cat_name, prio, status_val, svc, imp, urg,
            creator_email, assignee_email, team_name, hours_ago, res_notes
        ) in sample_tickets:
            created_at = now - timedelta(hours=hours_ago)
            pol = sla_map[prio]
            deadline = created_at + timedelta(hours=pol.resolution_time_hours)
            t = Ticket(
                ticket_number=num,
                title=title,
                description=desc,
                redacted_description=redact_sensitive_info(desc),
                category_id=cat_map[cat_name].id,
                category_name=cat_name,
                priority=prio,
                status=status_val,
                affected_service=svc,
                impact=imp,
                urgency=urg,
                predicted_category=cat_name,
                category_confidence=0.92,
                predicted_priority=prio,
                priority_confidence=0.89,
                requires_priority_review=(prio == "Critical"),
                sentiment_label="Concerned" if prio in ("High", "Critical") else "Neutral",
                sentiment_score=-0.2 if prio in ("High", "Critical") else 0.0,
                sla_breach_risk=0.72 if prio == "Critical" else 0.25,
                sla_breach_predicted=(prio == "Critical"),
                created_by=user_map[creator_email].id,
                assigned_to=user_map[assignee_email].id if assignee_email else None,
                assigned_team_id=team_map[team_name].id,
                sla_policy_id=pol.id,
                sla_deadline=deadline,
                resolution_notes=res_notes,
                created_at=created_at,
                updated_at=created_at,
                resolved_at=(created_at + timedelta(hours=4)) if status_val in ("Resolved", "Closed") else None,
            )
            db.add(t)
            db.flush()
            db.add(
                TicketHistory(
                    ticket_id=t.id,
                    changed_by=user_map[creator_email].id,
                    old_status=None,
                    new_status="Open",
                    activity_description=f"Ticket {num} created.",
                    created_at=created_at,
                )
            )
        db.add(
            Notification(
                user_id=user_map["admin@helpdesk.com"].id,
                title="Critical Incident Alert",
                message="TKT-1004 (Phishing Incident) requires human approval before containment.",
                link="/tickets/4",
            )
        )
        db.add(
            Notification(
                user_id=user_map["user@helpdesk.com"].id,
                title="Ticket Resolved",
                message="TKT-1005 (Outlook issue) has been resolved.",
                link="/tickets/5",
            )
        )

    db.commit()

    if index_rag:
        rag = get_rag_service()
        if len(rag.vector_store.list_all()) == 0:
            rag.reindex_all(db)
