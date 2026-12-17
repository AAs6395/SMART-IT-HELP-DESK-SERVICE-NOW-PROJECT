# 30 Technical Interview Questions & Answers — ResolveDesk AI

1. **How did you prevent data leakage between training and testing sets in ticket classification?**  
   We compute a SHA-256 fingerprint of normalized `(title || description)` in `ml/data_prep.py` and deduplicate **before** performing the stratified `train_test_split`, then assert disjoint hash sets across train, validation, and test splits.

2. **Why should sentiment analysis never determine ticket priority on its own?**  
   A frustrated employee with a minor cosmetic question should not preempt a calm report of a production database outage. Sentiment is surfaced only as an advisory empathy signal (`analyze_sentiment`), while priority uses ML + ITIL impact/urgency rules.

3. **How do you prevent data leakage in SLA breach prediction?**  
   `train_sla_breach_predictor` restricts features strictly to values known at ticket creation time (`category`, `priority`, `affected_service`, `impact`, `urgency`, `hour_of_day`, `team_backlog`, and text cues), excluding post-resolution timestamps or resolution notes.

4. **Why compare 5 classifiers instead of assuming the most complex model wins?**  
   High-dimensional sparse TF-IDF text often favors linear models (Logistic Regression, Linear SVM) with lower latency (~0.1–0.9 ms) over tree ensembles. Comparing all 5 on validation Macro-F1 ensures evidence-based model selection.

5. **Why use Macro F1-score alongside Accuracy for multi-class ticket classification?**  
   Accuracy can mask weak performance on minority categories. Macro F1 averages F1 equally across all 10 IT categories.

6. **How does your Hybrid RAG pipeline outperform pure semantic search?**  
   Dense embeddings capture paraphrased meaning, while sparse BM25 excels on exact error codes (`HTTP 504`, `OOMKilled`, `AADSTS50011`). Reciprocal Rank Fusion (RRF) merges both rankings, followed by a cross-feature reranker.

7. **How does ResolveDesk AI mitigate LLM hallucinations in troubleshooting recommendations?**  
   `KnowledgeRetrievalAgent` retrieves grounded chunks with `[KB-id]` citations, `ResolutionAgent` constrains generation to retrieved evidence, and `VerificationAgent` checks lexical overlap and citation validity.

8. **What RAG metrics do you measure in `rag/evaluator.py`?**  
   Context Precision, Context Recall, Citation Correctness, Answer Relevance, and Faithfulness (fraction of synthesized answer tokens grounded in retrieved context).

9. **Explain the 9-agent LangGraph architecture in `agents/graph.py`.**  
   `SupervisorAgent` coordinates `TicketUnderstandingAgent`, `ClassificationAgent`, `PriorityAgent`, `KnowledgeRetrievalAgent`, `ResolutionAgent`, `AssignmentAgent`, `VerificationAgent`, and `EscalationAgent` over a shared `IncidentWorkflowState`.

10. **How do you enforce safety for sensitive IT actions like IAM changes or server restarts?**  
    `VerificationAgent` scans ticket text and proposed actions against `SENSITIVE_ACTION_RULES` and creates `ApprovalRequest` records (`Pending`), blocking automatic execution until a human engineer or admin approves.

11. **How does your prompt injection protection work?**  
    `detect_prompt_injection` and `sanitize_prompt_input` in `backend/app/security.py` detect jailbreak/system-override patterns (`ignore previous instructions`, `reveal api key`, `<system>`) and neutralize them before RAG/LLM processing.

12. **How do you prevent sensitive credentials from leaking into LLM prompts or logs?**  
    `redact_sensitive_info` scrubs passwords, API keys (`AIza...`, `sk-...`), bearer tokens, SSNs, card numbers, and private keys before storing `redacted_description` or calling Gemini/Ollama.

13. **How is user-level data isolation enforced in the REST APIs?**  
    In `backend/app/routes/tickets.py`, employees can only list/read tickets where `created_by == current_user.id` and cannot see internal engineer comments (`is_internal=True`). Support engineers are scoped to assigned/team queues.

14. **How does duplicate ticket detection work?**  
    `detect_duplicate_tickets` encodes ticket title and description into vector representations and ranks existing tickets by cosine similarity above a configurable threshold.

15. **How does automatic ticket assignment balance accuracy and fairness?**  
    `recommend_assignment` scores each active `SupportTeam` on category specialization match, skill overlap, and current open-ticket capacity ratio, then selects the least-loaded qualified engineer.

16. **Why provide both Qdrant and a local NumPy vector fallback?**  
    Production deployments connect to Qdrant (`QDRANT_URL`), while local development, CI runners, and offline demos still execute identical cosine similarity and metadata filtering via `VectorStore`.

17. **How does JWT authentication handle token expiration cleanly?**  
    `backend/app/security.py` issues short-lived `access` tokens and longer-lived `refresh` tokens; the Axios interceptor in `frontend/src/lib/api.ts` transparently refreshes expired access tokens via `/api/v1/auth/refresh`.

18. **How is API rate limiting implemented?**  
    `RateLimiter` uses a Redis sorted-set sliding window when `REDIS_URL` is available, with a thread-safe in-memory sliding-window fallback, returning HTTP `429` when exceeded.

19. **How does ServiceNow integration handle rate limits and unavailable instances?**  
    `ServiceNowClient` retries HTTP `429` responses honoring `Retry-After` with exponential backoff, persists every request/response in `servicenow_sync_logs`, and defaults to a clearly labelled `mock` mode when credentials are unset.

20. **How did you upgrade the existing Flask project without breaking existing features?**  
    We preserved `app.py`, `models.py`, Jinja templates, and `tests/test_app.py` (all 17 tests continue passing) while adding the modular `backend/`, `ml/`, `rag/`, `agents/`, `integrations/`, and `frontend/` layers.

21. **How are database schema migrations managed?**  
    SQLAlchemy 2.0 models in `backend/app/models.py` integrate with Alembic (`backend/alembic/`) for versioned PostgreSQL and SQLite migrations.

22. **How do you handle class imbalance in ML training?**  
    We use `class_weight="balanced"` across linear/tree classifiers and perform minority-class oversampling strictly inside the training split (`_oversample_minority`) so validation and test distributions stay realistic.

23. **How are ML models versioned and served in production?**  
    `train_models.py` persists Joblib bundles alongside `model_registry.json` and `ModelVersion` database rows, while `ml/inference.py` caches loaded models in memory with `lru_cache` and logs latency per prediction.

24. **Why support both Gemini API and optional Ollama?**  
    Gemini provides fast cloud reasoning when `GEMINI_API_KEY` is configured, Ollama supports air-gapped on-prem LLMs, and the grounded evidence synthesizer ensures deterministic operation when neither is configured.

25. **How are SLA deadlines computed and monitored?**  
    `SLAPolicy` maps `Critical` (4h), `High` (8h), `Medium` (24h), and `Low` (48h) deadlines at creation time. `/api/v1/analytics/sla-monitoring` computes real-time countdowns alongside ML breach risk scores.

26. **What security headers and cookie/auth protections are applied?**  
    FastAPI middleware injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, rate-limit headers, CORS origin whitelisting, and Werkzeug/bcrypt password hashing.

27. **How does the React frontend structure role-based navigation?**  
    `AuthContext` stores the JWT-authenticated user profile, `ProtectedRoute` enforces role guards, and `Layout.tsx` renders tailored navigation and dashboards for `employee`, `support`, and `admin`.

28. **How is the application containerized for production?**  
    `Dockerfile.backend` builds the Python 3.12 FastAPI + ML image with pre-trained artifacts and `/health` checks; `Dockerfile.frontend` builds the React bundle and serves it via Nginx reverse-proxying `/api/` to the backend; `docker-compose.yml` wires PostgreSQL, Qdrant, Redis, Backend, and Frontend.

29. **What runs in your GitHub Actions CI pipeline?**  
    `.github/workflows/ci.yml` executes ML training verification, the full Pytest suite (legacy Flask + ML + RAG + Agents + FastAPI integration), plus TypeScript build and Vitest frontend tests.

30. **How would you deploy ResolveDesk AI on AWS at scale?**  
    Run stateless FastAPI and Nginx containers on ECS Fargate behind an ALB, backed by Amazon RDS PostgreSQL (Multi-AZ), ElastiCache Redis, Qdrant Cloud/ECS, Secrets Manager, and CloudWatch health/log monitoring.
