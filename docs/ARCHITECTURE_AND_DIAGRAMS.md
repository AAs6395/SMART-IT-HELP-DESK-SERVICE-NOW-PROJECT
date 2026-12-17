# ResolveDesk AI — System Architecture & Diagrams

## 1. System Architecture Diagram

```mermaid
flowchart LR
    U[Employee / Support Engineer / Admin] --> FE[React + TypeScript + Tailwind UI]
    FE -->|Axios + JWT Bearer| API[FastAPI REST Gateway]
    API --> SEC[Security Layer: JWT RBAC, Redaction, Prompt-Injection Guard, Rate Limiter]
    SEC --> PG[(PostgreSQL / SQLite Relational DB)]
    SEC --> RD[(Redis Rate Limiter & Cache)]
    SEC --> AG[LangGraph 9-Agent Supervisor]
    AG --> ML[Scikit-learn / XGBoost Joblib Models]
    AG --> RAG[Hybrid RAG: Dense Embeddings + BM25 + Reranker]
    RAG --> QD[(Qdrant Vector Store)]
    AG --> LLM[Gemini API / Optional Ollama / Grounded Fallback]
    AG --> HAG{Human Approval Gate}
    HAG -->|Approved| EXT[ServiceNow REST API & Email Outbox]
```

## 2. Machine Learning Pipeline Diagram

```mermaid
flowchart TD
    RAW[Raw ITSM Dataset: 1,625 rows] --> CLEAN[Missing Value Imputation & Text Normalization]
    CLEAN --> DEDUP[SHA-256 Deduplication Before Split: 25 duplicates removed]
    DEDUP --> SPLIT[Stratified Split: 1,120 Train / 240 Val / 240 Test]
    SPLIT --> FEAT[TF-IDF 1-2 n-grams + Prediction-Time Engineered Features]
    FEAT --> BAL[Class Imbalance Handling: class_weight & Train-Only Oversampling]
    BAL --> COMP[Compare: Logistic Regression, Naive Bayes, Random Forest, SVM, XGBoost]
    COMP --> VAL[Select Best Model on Validation Macro-F1]
    VAL --> EVAL[Held-out Test Evaluation: Accuracy, F1, ROC-AUC, Latency, Confusion Matrix]
    EVAL --> REG[Persist Joblib Artifacts + Versioned Model Registry]
```

## 3. Agentic AI (LangGraph) Workflow Diagram

```mermaid
flowchart TD
    START([Ticket Arrives]) --> SUP1[1. SupervisorAgent Init]
    SUP1 --> UND[2. TicketUnderstandingAgent: Issue, Service, Urgency, Impact, PII Redaction]
    UND --> CLS[3. ClassificationAgent: 10-Category ML Prediction]
    CLS --> PRI[4. PriorityAgent: ML + ITIL Business Rules + Critical Flag]
    PRI --> RAG[5. KnowledgeRetrievalAgent: Hybrid Qdrant RAG + Citations]
    RAG --> RES[6. ResolutionAgent: Grounded Troubleshooting Steps]
    RES --> ASN[7. AssignmentAgent: Team Skills & Workload Scoring]
    ASN --> VER[8. VerificationAgent: Citation Grounding & Sensitive Action Scan]
    VER --> ESC[9. EscalationAgent: SLA Risk & Critical Escalation]
    ESC --> SUP2[SupervisorAgent Finalize]
    SUP2 -->|Sensitive or Critical| GATE[Human Approval Request Created]
    SUP2 -->|Safe Standard Triage| DONE([Ticket Triaged & Routed])
```

## 4. Database Entity-Relationship (ER) Diagram

```mermaid
erDiagram
    ROLES ||--o{ USERS : assigns
    SUPPORT_TEAMS ||--o{ USERS : contains
    USERS ||--o{ TICKETS : creates
    USERS ||--o{ TICKETS : assigned_to
    TICKET_CATEGORIES ||--o{ TICKETS : categorizes
    SLA_POLICIES ||--o{ TICKETS : governs
    TICKETS ||--o{ TICKET_COMMENTS : has
    TICKETS ||--o{ TICKET_ASSIGNMENTS : tracks
    TICKETS ||--o{ TICKET_HISTORY : audits
    TICKETS ||--o{ AGENT_EXECUTION_LOGS : logs
    TICKETS ||--o{ MODEL_PREDICTIONS : records
    TICKETS ||--o{ APPROVAL_REQUESTS : gates
    TICKETS ||--o{ FEEDBACK : receives
    TICKETS ||--o{ SERVICENOW_SYNC_LOGS : syncs
    KNOWLEDGE_ARTICLES ||--o{ DOCUMENT_CHUNKS : chunks
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : triggers
```
