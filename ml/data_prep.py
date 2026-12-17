"""
ml/data_prep.py
---------------
Dataset generation (clearly labelled synthetic enterprise ITSM dataset),
data cleaning, missing value handling, text preprocessing, feature engineering,
deduplication prior to splitting (preventing train/test leakage), and stratified
train/validation/test splitting.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

ML_DIR = Path(__file__).resolve().parent
DATA_DIR = ML_DIR / "data"
DATASET_PATH = DATA_DIR / "it_tickets_dataset.csv"

CATEGORIES = [
    "Network issues",
    "Hardware issues",
    "Software issues",
    "Password and access issues",
    "Email issues",
    "Database issues",
    "Security incidents",
    "Cloud infrastructure issues",
    "Application errors",
    "Other issues",
]

PRIORITIES = ["Low", "Medium", "High", "Critical"]

STOP_WORDS = {
    "a", "an", "the", "and", "or", "in", "on", "at", "to", "for", "with", "by",
    "of", "is", "am", "are", "was", "were", "be", "been", "being", "have", "has",
    "had", "do", "does", "did", "can", "could", "will", "would", "should", "may",
    "might", "my", "me", "i", "we", "our", "you", "your", "it", "this", "that",
    "please", "need", "help", "thanks", "hello", "hi",
}

URGENCY_KEYWORDS = {
    "urgent", "immediately", "asap", "down", "outage", "production", "critical",
    "blocked", "cannot work", "all users", "emergency", "sev1", "broken", "crashed",
}
OUTAGE_KEYWORDS = {"outage", "down", "unreachable", "offline", "timeout", "503", "502", "unavailable"}
SECURITY_KEYWORDS = {"phishing", "ransomware", "breach", "malware", "unauthorized", "suspicious", "compromised", "virus", "ddos"}


# Clearly-labelled synthetic enterprise ticket templates per category
_TEMPLATES: dict[str, list[tuple[str, str, str, str, str]]] = {
    "Network issues": [
        ("VPN disconnects intermittently during remote work", "Corporate VPN client drops connection every 10 minutes with gateway timeout errors.", "Corporate VPN", "High", "High"),
        ("Office Wi-Fi shows no internet access on floor 3", "Multiple employees on the 3rd floor cannot reach internal servers or internet via CorpWiFi.", "Office Wi-Fi", "High", "Critical"),
        ("DNS resolution failing for internal intranet portals", "Browser fails with DNS_PROBE_FINISHED_NXDOMAIN when opening internal HR and ERP links.", "Internal DNS", "High", "High"),
        ("Ethernet wall port has no link light in Conference Room B", "Wired network jack in Conference Room B shows disconnected cable even with verified patch cord.", "LAN Switch", "Low", "Medium"),
        ("Firewall blocking outbound SFTP transfer to partner bank", "Automated treasury SFTP job times out on port 22 after last night firewall policy update.", "Perimeter Firewall", "Critical", "Critical"),
        ("High packet loss on branch office MPLS link", "VoIP calls drop and latency spikes above 400ms across the Chicago branch network.", "WAN / MPLS", "High", "High"),
        ("Cannot map finance shared network drive", "SMB share \\\\fs01\\finance returns network path not found after subnet migration.", "File Server", "Medium", "Medium"),
        ("Slow internet bandwidth in engineering wing", "Download speeds dropped under 2 Mbps across all workstations in Building West.", "Campus Network", "Medium", "Low"),
    ],
    "Hardware issues": [
        ("Laptop fails to power on after docking", "Pressing power button shows blinking amber LED for two seconds and no display output.", "Workstation Laptop", "High", "High"),
        ("External monitor flickering via USB-C dock", "Dual 4K display blanks out every few minutes when connected to Thunderbolt dock.", "Docking Station", "Medium", "Medium"),
        ("Shared laser printer jammed on 2nd floor", "HP LaserJet shows rear fuser jam error code 13.B2 and refuses to print.", "Office Printer", "Medium", "Low"),
        ("Laptop battery swollen and trackpad lifting", "ThinkPad chassis is bulging near palm rest and battery drains within 15 minutes.", "Workstation Laptop", "Critical", "High"),
        ("USB headset microphone not detected in Teams", "Audio playback works on speakers but headset mic is missing from device manager.", "Audio Peripherals", "Low", "Low"),
        ("Server rack UPS battery warning alarm", "Rack 4 APC UPS beeping continuously with replace battery indicator illuminated.", "Data Center UPS", "Critical", "Critical"),
        ("Wireless keyboard keys sticking and unresponsive", "Several keys on ergonomic wireless keyboard require multiple presses or repeat.", "Input Peripherals", "Low", "Low"),
        ("Scanner feeder pulling multiple pages simultaneously", "Document scanner on reception desk jams whenever more than three sheets are loaded.", "Office Scanner", "Low", "Medium"),
    ],
    "Software issues": [
        ("Microsoft Excel crashes when opening macro workbooks", "Excel 365 freezes and terminates with faulting module VBE7.DLL on financial models.", "Microsoft 365", "High", "High"),
        ("Request license activation for Adobe Acrobat Pro", "Creative team member sees trial expired banner and cannot edit contract PDFs.", "Adobe Creative Cloud", "Medium", "Medium"),
        ("Install Python data science tools on analytics workstation", "Need approved Anaconda and VS Code package installed for quarterly forecasting.", "Developer Tools", "Low", "Low"),
        ("Zoom client fails to update due to admin rights", "Zoom desktop prompts for administrator credentials during mandatory security patch.", "Video Conferencing", "Medium", "Medium"),
        ("Antivirus agent flagging internal build binary", "Endpoint protection quarantines signed CI test executable during local compile.", "Endpoint Security Agent", "High", "Medium"),
        ("SAP GUI throws runtime error after Windows patch", "SAP Logon 800 crashes immediately when exporting ALV reports to spreadsheet.", "SAP ERP Client", "High", "High"),
        ("AutoCAD license server unreachable from workstation", "CAD workstation reports FlexNet license checkout failed error -15.", "Engineering Software", "High", "Medium"),
        ("Browser extension policy blocking corporate password manager", "Chrome Enterprise update disabled approved enterprise vault plugin.", "Web Browser", "Medium", "Low"),
    ],
    "Password and access issues": [
        ("Active Directory account locked out after password change", "Account keeps locking every 15 minutes after resetting Windows domain password.", "Active Directory", "High", "High"),
        ("MFA push notifications not arriving on new phone", "Replaced mobile device and Okta Verify no longer prompts for two-factor login.", "Identity / SSO", "High", "High"),
        ("Request read-write permissions to Marketing SharePoint site", "New campaign coordinator needs contributor access approved by department lead.", "SharePoint IAM", "Low", "Low"),
        ("SSO SAML login loop on Salesforce portal", "Authenticating via Azure AD redirects endlessly back to login page with AADSTS50011.", "Identity / SSO", "Critical", "Critical"),
        ("Forgot password and self-service portal returns error", "Self-service password reset fails with SMS verification service unavailable.", "Identity / SSO", "High", "Medium"),
        ("Service account credentials expired for nightly ETL", "Data warehouse connector fails authentication because AD service secret rotated.", "Active Directory", "Critical", "Critical"),
        ("Need VPN group membership added for contractor", "External auditor onboarding requires temporary contractor VPN group assignment.", "Corporate VPN IAM", "Medium", "Medium"),
        ("Unable to unlock BitLocker recovery screen on reboot", "Laptop booted into BitLocker recovery prompt requesting 48-digit recovery key.", "Endpoint Encryption", "High", "High"),
    ],
    "Email issues": [
        ("Outlook desktop stuck on Trying to connect", "Mail client has not received messages since morning while webmail continues working.", "Microsoft Exchange", "High", "High"),
        ("Emails to external clients bouncing with SPF error", "Outbound invoices rejected with 550 5.7.1 SPF validation failure message.", "Mail Gateway", "Critical", "Critical"),
        ("Shared mailbox not appearing in Outlook sidebar", "Added to support@company.com distribution group but shared folder fails to automap.", "Microsoft Exchange", "Medium", "Low"),
        ("Large PDF attachments rejected exceeding size limit", "Sending 28MB architectural proposal bounces back stating message exceeds 25MB limit.", "Microsoft Exchange", "Low", "Low"),
        ("Calendar invites showing wrong time zone for London", "Recurring leadership sync shifted by one hour after daylight saving transition.", "Calendar Service", "Medium", "Medium"),
        ("Delay of 45 minutes on all incoming external emails", "Mail queue inspection shows external SMTP relay deferrals for all company users.", "Mail Gateway", "High", "High"),
        ("Apple Mail on iPhone prompting repeatedly for password", "iOS native mail app rejects modern auth token after conditional access update.", "Mobile Email", "Medium", "Medium"),
        ("Distribution list missing newly hired team members", "Emails sent to all-engineering@company.com exclude Q4 onboarding cohort.", "Microsoft Exchange", "Low", "Low"),
    ],
    "Database issues": [
        ("PostgreSQL production connection pool exhausted", "Order service logs FATAL remaining connection slots reserved for superuser.", "PostgreSQL Primary", "Critical", "Critical"),
        ("SQL Server reporting query timing out after 30s", "Monthly billing stored procedure causes high CPU and lock contention on replica.", "MS SQL Reporting", "High", "High"),
        ("Nightly database backup job failed with disk full", "pg_dump backup aborted at 82% on backup volume /mnt/pg_backups.", "Database Backup", "Critical", "High"),
        ("Redis cache cluster evicting session keys rapidly", "Redis memory usage hit 99% maxmemory causing frequent user logouts.", "Redis Cluster", "High", "High"),
        ("Database replication lag exceeding 180 seconds", "Read replica behind primary node causing stale customer dashboard data.", "PostgreSQL Replica", "High", "Medium"),
        ("Deadlock detected during inventory batch update", "Warehouse sync throws SQLSTATE 40P01 deadlock error during peak shift.", "Oracle ERP DB", "High", "High"),
        ("Request read-only analytics access to staging database", "BI analyst needs SELECT privilege on staging_warehouse schema for validation.", "Analytics Warehouse", "Low", "Low"),
        ("MongoDB index build slowing down catalog searches", "Unindexed regex query scanning 4M documents on product catalog collection.", "MongoDB Cluster", "Medium", "Medium"),
    ],
    "Security incidents": [
        ("Suspected phishing email with fake payroll login link", "Multiple staff received urgent payroll update email linking to lookalike domain.", "Email Security", "Critical", "Critical"),
        ("Unusual impossible-travel login alert from overseas IP", "SIEM triggered high-risk sign-in alert for CFO account from unrecognized ASN.", "SIEM / SOC", "Critical", "Critical"),
        ("Ransomware extension detected on department file share", "Endpoint EDR alerted on rapid file renaming with .locked suffix in shared folder.", "EDR / File Server", "Critical", "Critical"),
        ("Lost company smartphone containing corporate email", "Employee misplaced unlocked mobile device at airport and needs immediate remote wipe.", "MDM Security", "Critical", "High"),
        ("Unauthorized port scan originating from lab workstation", "IDS flagged Nmap sweep against internal subnet 10.20.0.0/16 from desktop PC.", "Network IDS", "High", "High"),
        ("Suspicious browser extension exfiltrating clipboard data", "Security audit spotted unapproved extension requesting read access on all sites.", "Endpoint Security", "High", "Medium"),
        ("SSL certificate expired on public customer portal", "Visitors receive NET::ERR_CERT_DATE_INVALID browser security warning.", "Web PKI / TLS", "Critical", "Critical"),
        ("USB flash drive plugged into restricted finance terminal", "DLP policy blocked removable storage write attempt on treasury workstation.", "DLP / Endpoint", "Medium", "Medium"),
    ],
    "Cloud infrastructure issues": [
        ("AWS EC2 production web tier failing health checks", "ALB target group marks 3 of 4 instances unhealthy with HTTP 502 bad gateway.", "AWS EC2 / ALB", "Critical", "Critical"),
        ("Kubernetes pods stuck in CrashLoopBackOff after deploy", "Payment microservice pods restart continuously with OOMKilled exit code 137.", "EKS Cluster", "Critical", "Critical"),
        ("S3 bucket lifecycle policy not archiving old logs", "Storage spend surged 40% because Glacier transition rule missed log prefix.", "AWS S3", "Low", "Low"),
        ("Terraform state lock stuck after CI pipeline abort", "Infrastructure deployment pipeline blocked waiting on DynamoDB state lock ID.", "Terraform / IaC", "Medium", "High"),
        ("CloudWatch disk space alarm triggered on Jenkins node", "Build agent root volume at 94% utilization due to stale Docker build cache.", "CI/CD Cloud Runner", "High", "Medium"),
        ("AWS IAM role permission denied writing to SQS queue", "Lambda consumer fails with AccessDenied on sqs:SendMessage in eu-west-1.", "AWS IAM / SQS", "High", "High"),
        ("Azure App Service scaling rules not triggering under load", "CPU stayed above 85% for 20 minutes without provisioning extra worker instances.", "Azure Cloud", "High", "Medium"),
        ("Docker container registry pull rate limit reached", "CI runners fail pulling base images with 429 Too Many Requests error.", "Container Registry", "Medium", "Medium"),
    ],
    "Application errors": [
        ("HR portal throws HTTP 500 Internal Server Error on submit", "Submitting annual leave form fails with unhandled NullPointerException in backend.", "HR Portal", "High", "High"),
        ("CRM dashboard widgets spin forever after login", "Frontend API call /api/pipeline returns 504 Gateway Timeout for sales reps.", "Salesforce / CRM", "High", "High"),
        ("Checkout API returning validation error on valid postal codes", "UK customers receive 422 Unprocessable Entity when entering alphanumeric postcodes.", "E-Commerce API", "Critical", "High"),
        ("PDF invoice generator producing blank second page", "Customer billing export cuts off line-item table when order exceeds 18 items.", "Billing Service", "Medium", "Medium"),
        ("Mobile expense app crashes when uploading receipt photo", "Android build 4.2.1 force closes on camera capture for Pixel devices.", "Expense Mobile App", "Medium", "Medium"),
        ("SSO callback returns invalid CSRF state token", "Users authenticating into internal wiki see 403 invalid state after 5 minutes.", "Internal Wiki", "Medium", "Low"),
        ("Payroll batch export generates duplicate employee rows", "CSV export contains duplicate entries for employees who changed cost centers.", "Payroll Application", "High", "High"),
        ("Search autocomplete returning stale archived records", "Helpdesk search dropdown suggests deleted items after cache invalidation missed.", "Search Microservice", "Low", "Low"),
    ],
    "Other issues": [
        ("Request IT onboarding kit for new hire starting Monday", "Need standard laptop, badge activation, and welcome credentials prepared for new analyst.", "IT Onboarding", "Medium", "Medium"),
        ("Update office floor seating directory map", "Facilities moved five desks in Building A and need phone extensions updated.", "Workplace Directory", "Low", "Low"),
        ("Schedule IT equipment disposal for decommissioned PCs", "Twelve obsolete desktops in storage room require certified data wipe and recycling.", "Asset Management", "Low", "Low"),
        ("General question about corporate AI acceptable use policy", "Employee asking which generative AI tools are approved for summarizing meeting notes.", "IT Governance", "Low", "Low"),
        ("Audio-visual support requested for Friday town hall", "Need technician on standby for auditorium wireless mics and livestream setup.", "AV Event Support", "Medium", "Medium"),
        ("Move desk phone and workstation to new cubicle", "Relocating from cubicle 4B to 2C next Tuesday morning; need port patched.", "Workplace Move", "Low", "Low"),
        ("Request vendor security questionnaire review", "Procurement needs IT review for new SaaS survey vendor compliance checklist.", "Vendor Risk", "Medium", "Low"),
        ("Lost office building smart keycard badge", "Need deactivated old badge replaced at security desk before tomorrow shift.", "Physical Access", "High", "Medium"),
    ],
}

_CONTEXT_PREFIXES = [
    "",
    "Urgent follow-up: ",
    "Team blocked: ",
    "Since this morning, ",
    "After recent update, ",
    "Multiple users reporting: ",
    "Single user report: ",
    "Recurring issue: ",
    "Production alert: ",
    "Department request: ",
]

_CONTEXT_SUFFIXES = [
    "",
    " Please advise on next steps.",
    " Happening consistently across restarts.",
    " Affecting multiple team members in Operations.",
    " No workaround found so far.",
    " Need resolution before end of business day.",
    " Started right after scheduled maintenance window.",
    " Error persists on both wired and wireless networks.",
]


def clean_text(text: str) -> str:
    """Clean and normalize ticket text for ML vectorization."""
    if not isinstance(text, str):
        return ""
    text = text.lower()
    text = re.sub(r"https?://\S+", " url ", text)
    text = re.sub(r"[^\w\s\-_/]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    tokens = [tok for tok in text.split() if tok not in STOP_WORDS and len(tok) > 1]
    return " ".join(tokens)


def extract_engineered_features(df: pd.DataFrame) -> pd.DataFrame:
    """Extract deterministic prediction-time features (no post-resolution leakage)."""
    out = pd.DataFrame(index=df.index)
    combined = (df["title"].fillna("") + " " + df["description"].fillna("")).str.lower()
    out["text_length"] = combined.str.len().astype(float)
    out["word_count"] = combined.str.split().str.len().astype(float)
    out["urgency_kw_count"] = combined.apply(
        lambda t: sum(1 for kw in URGENCY_KEYWORDS if kw in t)
    ).astype(float)
    out["outage_kw_count"] = combined.apply(
        lambda t: sum(1 for kw in OUTAGE_KEYWORDS if kw in t)
    ).astype(float)
    out["security_kw_count"] = combined.apply(
        lambda t: sum(1 for kw in SECURITY_KEYWORDS if kw in t)
    ).astype(float)

    impact_map = {"Low": 1.0, "Medium": 2.0, "High": 3.0, "Critical": 4.0}
    urgency_map = {"Low": 1.0, "Medium": 2.0, "High": 3.0, "Critical": 4.0}
    out["impact_num"] = df["impact"].map(impact_map).fillna(2.0)
    out["urgency_num"] = df["urgency"].map(urgency_map).fillna(2.0)
    out["hour_of_day"] = pd.to_numeric(df.get("hour_of_day", 10), errors="coerce").fillna(10.0)
    out["is_business_hours"] = ((out["hour_of_day"] >= 8) & (out["hour_of_day"] <= 18)).astype(float)
    out["team_backlog"] = pd.to_numeric(df.get("team_backlog", 5), errors="coerce").fillna(5.0)
    return out


_AMBIGUOUS_BRIDGES = [
    " User also mentioned slow portal loading and temporary login timeout.",
    " Error appeared after recent system update and network reconnect.",
    " Logs show intermittent service error across workstation and cloud endpoint.",
    " Ticket escalated from help desk chat after basic restart did not resolve.",
    " Issue impacts email alerts and database sync on the same workstation.",
]

_WORD_SYNONYMS = {
    "error": ["failure", "exception", "fault", "alert"],
    "slow": ["sluggish", "lagging", "delayed", "degraded"],
    "cannot": ["unable to", "fails to", "blocked from"],
    "crash": ["freeze", "terminate", "hang", "abort"],
    "disconnects": ["drops", "loses connection", "times out"],
    "access": ["login", "permission", "connectivity"],
}


def _paraphrase_text(text: str, rng: np.random.Generator) -> str:
    words = text.split()
    out = []
    for w in words:
        lw = w.lower().strip(".,")
        if lw in _WORD_SYNONYMS and rng.random() < 0.45:
            out.append(str(rng.choice(_WORD_SYNONYMS[lw])))
        else:
            out.append(w)
    return " ".join(out)


def generate_synthetic_dataset(output_path: Path = DATASET_PATH, seed: int = 42) -> pd.DataFrame:
    """
    Generate a clearly-labelled synthetic enterprise IT support dataset (~1,600 rows)
    covering all 10 categories, priorities, impact/urgency, and realistic SLA breach flags.
    Includes realistic vocabulary overlap, paraphrasing, missing metadata, and duplicate
    tickets to rigorously exercise cleaning, deduplication, and model comparison.
    """
    rng = np.random.default_rng(seed)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rows = []

    ticket_idx = 1
    for category, templates in _TEMPLATES.items():
        # Create ~160 tickets per category (8 templates x 20 variations)
        for template_idx, (base_title, base_desc, service, base_impact, base_urgency) in enumerate(templates):
            for var_idx in range(20):
                prefix = _CONTEXT_PREFIXES[(template_idx + var_idx) % len(_CONTEXT_PREFIXES)]
                suffix = _CONTEXT_SUFFIXES[(template_idx * 3 + var_idx) % len(_CONTEXT_SUFFIXES)]
                bridge = _AMBIGUOUS_BRIDGES[int(rng.integers(0, len(_AMBIGUOUS_BRIDGES)))] if rng.random() < 0.55 else ""
                title = _paraphrase_text(f"{prefix}{base_title}".strip(), rng)
                desc = _paraphrase_text(f"{base_desc}{suffix}{bridge} (Case {ticket_idx})".strip(), rng)

                # Simulate realistic 6% cross-category boundary ambiguity
                assigned_category = category
                if rng.random() < 0.06:
                    assigned_category = str(rng.choice(CATEGORIES))

                # Vary impact/urgency slightly around base
                levels = ["Low", "Medium", "High", "Critical"]
                imp_idx = levels.index(base_impact)
                urg_idx = levels.index(base_urgency)
                if rng.random() < 0.18:
                    imp_idx = int(np.clip(imp_idx + rng.choice([-1, 1]), 0, 3))
                if rng.random() < 0.18:
                    urg_idx = int(np.clip(urg_idx + rng.choice([-1, 1]), 0, 3))

                impact = levels[imp_idx]
                urgency = levels[urg_idx]

                # Priority follows realistic ITIL impact x urgency matrix + text urgency signal
                score = (imp_idx + urg_idx) / 2.0
                if "outage" in (title + desc).lower() or "ransomware" in desc.lower() or "production" in desc.lower():
                    score += 0.7
                if score >= 2.6:
                    priority = "Critical"
                elif score >= 1.8:
                    priority = "High"
                elif score >= 0.9:
                    priority = "Medium"
                else:
                    priority = "Low"

                hour_of_day = int(rng.integers(0, 24))
                team_backlog = int(rng.integers(1, 24))

                # Realistic SLA breach probability driven by prediction-time signals + noise
                breach_logit = (
                    -1.7
                    + 0.12 * team_backlog
                    + (0.9 if priority == "Critical" else 0.45 if priority == "High" else -0.2)
                    + (0.55 if hour_of_day < 7 or hour_of_day > 19 else -0.25)
                    + (0.45 if category in ("Database issues", "Security incidents", "Cloud infrastructure issues") else 0.0)
                )
                breach_prob = 1.0 / (1.0 + np.exp(-breach_logit))
                sla_breached = int(rng.random() < breach_prob)

                rows.append(
                    {
                        "ticket_id": f"SYN-{ticket_idx:05d}",
                        "title": title,
                        "description": desc,
                        "category": assigned_category,
                        "priority": priority,
                        "affected_service": service if rng.random() > 0.03 else np.nan,
                        "impact": impact if rng.random() > 0.02 else np.nan,
                        "urgency": urgency if rng.random() > 0.02 else np.nan,
                        "hour_of_day": hour_of_day,
                        "team_backlog": team_backlog,
                        "sla_breached": sla_breached,
                        "data_source": "synthetic_demo_v1",
                    }
                )
                ticket_idx += 1

    # Add 25 intentional exact duplicates to verify pre-split deduplication removes them
    for dup in rows[:25]:
        dup_copy = dict(dup)
        dup_copy["ticket_id"] = f"SYN-{ticket_idx:05d}"
        rows.append(dup_copy)
        ticket_idx += 1

    df = pd.DataFrame(rows)
    df.to_csv(output_path, index=False)
    return df


def load_and_prepare_dataset(
    csv_path: Path = DATASET_PATH,
    test_size: float = 0.15,
    val_size: float = 0.15,
    random_state: int = 42,
    force_regenerate: bool = False,
) -> dict:
    """
    Load dataset, clean text, handle missing values, remove duplicate tickets BEFORE
    splitting (preventing train/val/test leakage), and return stratified splits.
    """
    if force_regenerate or not csv_path.exists():
        df = generate_synthetic_dataset(csv_path, seed=random_state)
    else:
        df = pd.read_csv(csv_path)

    raw_count = len(df)
    # 1. Drop rows missing essential text or labels
    df = df.dropna(subset=["title", "description", "category", "priority"]).copy()

    # 2. Impute missing non-target columns
    df["affected_service"] = df["affected_service"].fillna("General IT")
    df["impact"] = df["impact"].fillna("Medium")
    df["urgency"] = df["urgency"].fillna("Medium")
    df["hour_of_day"] = pd.to_numeric(df["hour_of_day"], errors="coerce").fillna(10).astype(int)
    df["team_backlog"] = pd.to_numeric(df["team_backlog"], errors="coerce").fillna(5).astype(int)

    # 3. Clean text & build fingerprint hash to prevent duplicate tickets across splits
    df["clean_text"] = (df["title"] + " " + df["description"]).apply(clean_text)
    df["text_hash"] = (df["title"].str.lower().str.strip() + "||" + df["description"].str.lower().str.strip()).apply(
        lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()
    )
    df = df.drop_duplicates(subset=["text_hash"]).reset_index(drop=True)
    dedup_count = len(df)

    # 4. Stratified Train / Val / Test Split
    train_df, temp_df = train_test_split(
        df,
        test_size=(val_size + test_size),
        stratify=df["category"],
        random_state=random_state,
    )
    relative_test = test_size / (val_size + test_size)
    val_df, test_df = train_test_split(
        temp_df,
        test_size=relative_test,
        stratify=temp_df["category"],
        random_state=random_state,
    )

    # Verify zero hash overlap across splits
    train_hashes = set(train_df["text_hash"])
    val_hashes = set(val_df["text_hash"])
    test_hashes = set(test_df["text_hash"])
    assert train_hashes.isdisjoint(val_hashes), "Data leakage between train and validation!"
    assert train_hashes.isdisjoint(test_hashes), "Data leakage between train and test!"
    assert val_hashes.isdisjoint(test_hashes), "Data leakage between validation and test!"

    return {
        "raw_count": raw_count,
        "dedup_count": dedup_count,
        "duplicates_removed": raw_count - dedup_count,
        "train_df": train_df.reset_index(drop=True),
        "val_df": val_df.reset_index(drop=True),
        "test_df": test_df.reset_index(drop=True),
    }
