# ResolveDesk AI – Intelligent IT Help Desk & Incident Resolution System

*(Upgraded from the Smart IT Help Desk Management System while preserving backward compatibility with the original Flask app and all 17 original tests.)*

**ResolveDesk AI** is an enterprise IT Service Management (ITSM) platform combining **Machine Learning**, **Hybrid Qdrant RAG**, a **9-Agent LangGraph Workflow**, **FastAPI**, **React + TypeScript + Tailwind CSS**, and **ServiceNow REST Integration**.

---

## Key Capabilities

- **Role-Based Access Control (RBAC)**: Dedicated portals and data isolation for **Employee** (`employee`), **Support Engineer** (`support`), and **Administrator** (`admin`).
- **Machine Learning Suite (`ml/`)**:
  - **10-Category Ticket Classification**: Compares Logistic Regression, Naive Bayes, Random Forest, SVM, and XGBoost (with `HistGradientBoostingClassifier` fallback when `xgboost` is absent) using pre-split SHA-256 deduplicated data.
  - **Priority Prediction**: ML + ITIL impact/urgency rules + mandatory human review for `Critical` incidents.
  - **Duplicate Detection**: Embeddings + cosine similarity against existing tickets.
  - **Advisory Sentiment Analysis**: Flags frustrated users for support empathy without driving priority alone.
  - **Leakage-Free SLA Breach Prediction**: Uses strictly prediction-time features.
  - **Auto Team & Engineer Assignment**: Scores category specialization, skills, and current open workload.
- **Enterprise Hybrid RAG (`rag/`)**:
  - Chunking, dense embeddings (`SentenceTransformer` with deterministic 384-dim offline fallback), **Qdrant** vector store (with local NumPy fallback), **Hybrid Retrieval (Dense + BM25 + RRF)**, reranking, metadata filtering, `[KB-id]` citations, and automated RAG evaluation (`Context Precision`, `Context Recall`, `Citation Correctness`, `Answer Relevance`, `Faithfulness`).
- **LangGraph 9-Agent Architecture (`agents/graph.py`)**:
  - `SupervisorAgent`, `TicketUnderstandingAgent`, `ClassificationAgent`, `PriorityAgent`, `KnowledgeRetrievalAgent`, `ResolutionAgent`, `AssignmentAgent`, `VerificationAgent`, and `EscalationAgent`.
  - **Human Approval Gates**: Sensitive actions (permission/IAM changes, service restarts, infrastructure changes) and Critical escalations never execute automatically and require human approval.
- **Security Hardening (`backend/app/security.py`)**:
  - JWT access/refresh tokens, password hashing, PII/secret redaction, prompt-injection detection, Redis/in-memory sliding-window rate limiting, and immutable `audit_logs`.
- **ServiceNow Integration (`integrations/servicenow.py`)**:
  - Create, retrieve, update incidents, fetch assignment groups, map 10 categories, handle HTTP 429 retries, log sync payloads, and run in a clearly labelled **Mock Mode** when no live ServiceNow instance is connected.

---

## Demo Login Credentials

| Role | Email | Password |
|---|---|---|
| **Administrator** | `admin@helpdesk.com` | `Admin@123` |
| **Support Engineer** | `support@helpdesk.com` | `Support@123` |
| **Employee** | `user@helpdesk.com` | `User@123` |

---

## Quick Start (Local Development)

### 1. Train ML Artifacts
```bash
pip install -r requirements.txt
python -m ml.train_models
```

### 2. Run FastAPI Backend (Swagger UI at `http://127.0.0.1:8000/docs`)
```bash
uvicorn backend.app.main:app --reload --port 8000
```

### 3. Run React TypeScript Frontend (`http://127.0.0.1:5173`)
```bash
cd frontend
npm install
npm run dev
```

### 4. Legacy Flask UI (Preserved)
```bash
python app.py
# Opens at http://127.0.0.1:5000/
```

### 5. Docker Compose (PostgreSQL + Qdrant + Redis + FastAPI + React/Nginx)
```bash
cp .env.example .env
docker compose up --build
```

---

## Running Automated Tests

```bash
# Full Python test suite (Legacy Flask + ML + RAG + Agents + FastAPI + ServiceNow)
pytest -v

# Frontend TypeScript build & Vitest tests
cd frontend
npm test
npm run build
```

---

## Project Architecture & Documentation

- [System, ML, Agent & ER Diagrams](docs/ARCHITECTURE_AND_DIAGRAMS.md)
- [Dataset Documentation](docs/DATASET_DOCUMENTATION.md)
- [Model & RAG Evaluation Report](docs/MODEL_EVALUATION_REPORT.md)
- [ServiceNow Integration Guide](docs/SERVICENOW_GUIDE.md)
- [AWS Production Deployment Guide](docs/AWS_DEPLOYMENT.md)
- [Phased Development Checklist](docs/DEVELOPMENT_CHECKLIST.md)
- [Resume-Ready Description](docs/RESUME_DESCRIPTION.md)
- [30 Technical Interview Q&As](docs/INTERVIEW_QA_30.md)
