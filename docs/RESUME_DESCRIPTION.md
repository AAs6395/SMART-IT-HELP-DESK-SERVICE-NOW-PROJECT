# Resume-Ready Project Description

**ResolveDesk AI — Enterprise Intelligent IT Help Desk & Incident Resolution Platform**  
*Tech Stack: Python 3.12, FastAPI, SQLAlchemy 2.0, PostgreSQL, Qdrant, Redis, Scikit-learn, XGBoost, LangGraph, Gemini API, React 18, TypeScript, Tailwind CSS, Recharts, Docker, GitHub Actions, AWS*

- Architected and upgraded a full-stack enterprise ITSM platform featuring a FastAPI + PostgreSQL backend, React + TypeScript + Tailwind frontend (15 role-based pages with dark/light theme), and legacy Flask compatibility.
- Built an end-to-end NLP/ML triage pipeline with pre-split SHA-256 deduplication, comparing 5 classifiers across 10 IT categories (93.33% test accuracy, 0.9330 Macro-F1), ITIL priority prediction with Critical human-review flags, cosine-similarity duplicate detection, advisory frustration sentiment analysis, and leakage-free SLA breach forecasting.
- Engineered a Hybrid Qdrant RAG engine combining dense embeddings and BM25 sparse search with Reciprocal Rank Fusion (RRF), cross-feature reranking, metadata filtering, verifiable `[KB-id]` citations, and automated RAG quality evaluation.
- Orchestrated a 9-agent LangGraph resolution workflow (`TicketUnderstanding`, `Classification`, `Priority`, `KnowledgeRetrieval`, `Resolution`, `Assignment`, `Verification`, `Escalation`, `Supervisor`) with human-in-the-loop approval gates blocking automatic execution of sensitive actions.
- Implemented JWT RBAC, PII/credential redaction, prompt-injection defense, sliding-window Redis rate limiting, immutable audit logging, and ServiceNow Table REST API synchronization with an explicit Mock Integration Mode.
