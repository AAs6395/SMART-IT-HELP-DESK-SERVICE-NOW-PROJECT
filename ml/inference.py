"""
ml/inference.py
---------------
Production inference service for ResolveDesk AI ML & NLP modules:
1. Ticket Category Classification (loads Joblib model)
2. Priority Prediction (loads Joblib model + ITIL rule overrides + Critical human-review flag)
3. Duplicate Ticket Detection (sentence embeddings + cosine similarity)
4. Sentiment Analysis (identifies frustrated/dissatisfied users; advisory only, never drives priority alone)
5. SLA Breach Prediction (prediction-time features only)
6. Automatic Ticket Assignment (category + team skills + workload scoring)
"""

from __future__ import annotations

import os

# Prevent noisy loky/wmic physical-core warning on Windows 11
os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 4))

import math
import re
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from ml.data_prep import clean_text, extract_engineered_features
from ml.train_models import ARTIFACTS_DIR, run_training_pipeline

# Frustration / dissatisfaction lexicon for advisory sentiment analysis
_FRUSTRATION_TERMS = {
    "frustrated", "unacceptable", "terrible", "horrible", "angry", "furious",
    "useless", "broken again", "still broken", "weeks", "days", "ridiculous",
    "nobody responds", "no response", "escalate", "wasting time", "awful",
    "disappointed", "annoyed", "sick of", "fed up", "pathetic", "worst",
}
_POSITIVE_TERMS = {
    "please", "thank", "thanks", "appreciate", "helpful", "great", "good", "kindly",
}

_MODEL_LOCK = threading.Lock()


def _ensure_artifacts_exist() -> None:
    required = [
        ARTIFACTS_DIR / "ticket_classifier.joblib",
        ARTIFACTS_DIR / "priority_predictor.joblib",
        ARTIFACTS_DIR / "sla_breach_predictor.joblib",
    ]
    if not all(path.exists() for path in required):
        with _MODEL_LOCK:
            if not all(path.exists() for path in required):
                run_training_pipeline()


@lru_cache(maxsize=1)
def _load_models() -> dict[str, Any]:
    _ensure_artifacts_exist()
    return {
        "classifier": joblib.load(ARTIFACTS_DIR / "ticket_classifier.joblib"),
        "priority": joblib.load(ARTIFACTS_DIR / "priority_predictor.joblib"),
        "sla": joblib.load(ARTIFACTS_DIR / "sla_breach_predictor.joblib"),
    }


def reload_models() -> None:
    _load_models.cache_clear()
    _load_models()


def predict_category(title: str, description: str) -> dict[str, Any]:
    start = time.perf_counter()
    bundle = _load_models()["classifier"]
    cleaned = clean_text(f"{title} {description}")
    model = bundle["model"]
    le = bundle["label_encoder"]

    probs = model.predict_proba([cleaned])[0]
    best_idx = int(np.argmax(probs))
    category = str(le.inverse_transform([best_idx])[0])
    confidence = float(probs[best_idx])

    top3_idx = np.argsort(probs)[::-1][:3]
    top_candidates = [
        {"category": str(le.inverse_transform([int(i)])[0]), "confidence": round(float(probs[int(i)]), 4)}
        for i in top3_idx
    ]

    latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
    return {
        "predicted_category": category,
        "confidence": round(confidence, 4),
        "top_candidates": top_candidates,
        "algorithm": bundle.get("algorithm", "ML Classifier"),
        "model_version": bundle.get("version", "v1.0.0"),
        "latency_ms": latency_ms,
    }


def predict_priority(
    title: str,
    description: str,
    affected_service: str = "General IT",
    impact: str = "Medium",
    urgency: str = "Medium",
    hour_of_day: int = 10,
    team_backlog: int = 5,
) -> dict[str, Any]:
    """
    Predict ticket priority using trained ML model + deterministic business rules.
    Critical decisions explicitly flag `requires_human_review = True`.
    Note: Sentiment is intentionally excluded from driving priority alone.
    """
    start = time.perf_counter()
    bundle = _load_models()["priority"]
    cleaned = clean_text(f"{title} {description}")

    row = pd.DataFrame(
        [
            {
                "title": title,
                "description": description,
                "clean_text": cleaned,
                "affected_service": affected_service or "General IT",
                "impact": impact or "Medium",
                "urgency": urgency or "Medium",
                "hour_of_day": hour_of_day,
                "team_backlog": team_backlog,
            }
        ]
    )
    eng = extract_engineered_features(row)
    features = pd.concat(
        [row[["clean_text", "affected_service", "impact", "urgency"]], eng], axis=1
    )

    model = bundle["model"]
    le = bundle["label_encoder"]
    probs = model.predict_proba(features)[0]
    best_idx = int(np.argmax(probs))
    ml_priority = str(le.inverse_transform([best_idx])[0])
    confidence = float(probs[best_idx])

    # Business-rule overrides for production outages & active security threats
    lower_text = f"{title} {description}".lower()
    rule_override = None
    final_priority = ml_priority

    if any(kw in lower_text for kw in ("ransomware", "data breach", "production down", "all users affected", "sev1")):
        final_priority = "Critical"
        rule_override = "Escalated to Critical by ITIL outage/security policy rule."
    elif impact == "Critical" and urgency == "Critical":
        final_priority = "Critical"
        rule_override = "Critical Impact + Critical Urgency matrix rule applied."
    elif impact == "Low" and urgency == "Low" and final_priority == "Critical":
        final_priority = "Medium"
        rule_override = "Downgraded Critical prediction due to Low Impact & Low Urgency."

    requires_human_review = final_priority == "Critical" or confidence < 0.55

    latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
    return {
        "predicted_priority": final_priority,
        "ml_raw_priority": ml_priority,
        "confidence": round(confidence, 4),
        "rule_override": rule_override,
        "requires_human_review": requires_human_review,
        "model_version": bundle.get("version", "v1.0.0"),
        "latency_ms": latency_ms,
    }


def analyze_sentiment(text: str) -> dict[str, Any]:
    """
    Analyze user sentiment / frustration to alert support engineers.
    Strictly advisory: never determines ticket priority alone.
    """
    if not text:
        return {
            "label": "Neutral",
            "score": 0.0,
            "is_frustrated": False,
            "matched_cues": [],
            "advisory_note": "Advisory only: sentiment does not override SLA priority.",
        }

    lower = text.lower()
    frustration_hits = [term for term in _FRUSTRATION_TERMS if term in lower]
    positive_hits = [term for term in _POSITIVE_TERMS if term in lower]
    exclamations = lower.count("!")
    all_caps_words = len(re.findall(r"\b[A-Z]{4,}\b", text))

    raw_score = (
        len(positive_hits) * 0.22
        - len(frustration_hits) * 0.38
        - min(exclamations, 4) * 0.08
        - min(all_caps_words, 4) * 0.07
    )
    score = max(-1.0, min(1.0, round(raw_score, 4)))

    if score <= -0.35 or len(frustration_hits) >= 1:
        label = "Frustrated"
        is_frustrated = True
    elif score < -0.1:
        label = "Concerned"
        is_frustrated = False
    elif score >= 0.2:
        label = "Positive"
        is_frustrated = False
    else:
        label = "Neutral"
        is_frustrated = False

    return {
        "label": label,
        "score": score,
        "is_frustrated": is_frustrated,
        "matched_cues": frustration_hits[:5],
        "advisory_note": "Advisory context for empathy & communication; does not determine priority alone.",
    }


def predict_sla_breach(
    title: str,
    description: str,
    category: str,
    priority: str,
    affected_service: str = "General IT",
    impact: str = "Medium",
    urgency: str = "Medium",
    hour_of_day: int = 10,
    team_backlog: int = 5,
) -> dict[str, Any]:
    """Predict likelihood of SLA breach using prediction-time features only."""
    start = time.perf_counter()
    bundle = _load_models()["sla"]
    row = pd.DataFrame(
        [
            {
                "title": title,
                "description": description,
                "category": category or "Other issues",
                "priority": priority or "Medium",
                "affected_service": affected_service or "General IT",
                "impact": impact or "Medium",
                "urgency": urgency or "Medium",
                "hour_of_day": hour_of_day,
                "team_backlog": team_backlog,
            }
        ]
    )
    eng = extract_engineered_features(row)
    features = pd.concat([row[["category", "priority", "affected_service"]], eng], axis=1)
    prob = float(bundle["model"].predict_proba(features)[0][1])
    latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

    risk_tier = "High" if prob >= 0.65 else "Medium" if prob >= 0.4 else "Low"
    return {
        "breach_probability": round(prob, 4),
        "will_breach": prob >= 0.5,
        "risk_tier": risk_tier,
        "model_version": bundle.get("version", "v1.0.0"),
        "latency_ms": latency_ms,
    }


def detect_duplicate_tickets(
    query_text: str,
    existing_tickets: list[dict[str, Any]],
    threshold: float = 0.42,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """
    Detect similar existing tickets using embeddings + cosine similarity.
    Uses the shared RAG embedding provider (SentenceTransformers when cached,
    or TF-IDF/LSA embedding fallback offline).
    """
    if not query_text.strip() or not existing_tickets:
        return []

    corpus_texts = [f"{t.get('title', '')} {t.get('description', '')}" for t in existing_tickets]
    try:
        from rag.embeddings import get_embedding_provider

        provider = get_embedding_provider()
        if provider.backend_name == "sentence-transformers":
            q_vec = np.array(provider.embed_query(query_text)).reshape(1, -1)
            doc_vecs = np.array(provider.embed_documents(corpus_texts))
            sims = cosine_similarity(q_vec, doc_vecs)[0]
        else:
            vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
            mat = vec.fit_transform([query_text] + corpus_texts)
            sims = cosine_similarity(mat[0:1], mat[1:])[0]
    except Exception:
        vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        mat = vec.fit_transform([query_text] + corpus_texts)
        sims = cosine_similarity(mat[0:1], mat[1:])[0]

    ranked_indices = np.argsort(sims)[::-1][:top_k]
    matches = []
    for idx in ranked_indices:
        score = float(sims[int(idx)])
        if score >= threshold:
            ticket = existing_tickets[int(idx)]
            matches.append(
                {
                    "ticket_id": ticket["id"],
                    "ticket_number": ticket["ticket_number"],
                    "title": ticket["title"],
                    "status": ticket["status"],
                    "category": ticket.get("category_name", ""),
                    "similarity_score": round(score, 4),
                }
            )
    return matches


def recommend_assignment(
    category: str,
    teams: list[dict[str, Any]],
    engineers: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Recommend support team and engineer using category match, skill overlap,
    and current open workload balance.
    """
    cat_lower = (category or "").lower()
    best_team = None
    best_team_score = -1.0

    for team in teams:
        if not team.get("is_active", True):
            continue
        spec = (team.get("specialization") or "").lower()
        skills = [s.lower() for s in (team.get("skills") or [])]
        active_load = int(team.get("active_tickets", 0))
        capacity = max(int(team.get("max_capacity", 25)), 1)

        cat_match = 2.0 if (cat_lower in spec or any(word in spec for word in cat_lower.split() if len(word) > 3)) else 0.0
        skill_match = sum(0.6 for s in skills if s in cat_lower or any(w in s for w in cat_lower.split() if len(w) > 3))
        load_penalty = (active_load / capacity) * 1.5
        score = cat_match + skill_match - load_penalty

        if score > best_team_score:
            best_team_score = score
            best_team = team

    recommended_engineer = None
    if best_team:
        team_engineers = [e for e in engineers if e.get("team_id") == best_team["id"] and e.get("is_active", True)]
        if not team_engineers:
            team_engineers = [e for e in engineers if e.get("is_active", True)]
        if team_engineers:
            recommended_engineer = min(
                team_engineers,
                key=lambda e: (int(e.get("active_tickets", 0)), -len(e.get("skills") or [])),
            )

    return {
        "recommended_team_id": best_team["id"] if best_team else None,
        "recommended_team_name": best_team["name"] if best_team else "General IT Service Desk",
        "recommended_engineer_id": recommended_engineer["id"] if recommended_engineer else None,
        "recommended_engineer_name": recommended_engineer["name"] if recommended_engineer else None,
        "reason": (
            f"Matched category '{category}' to team '{best_team['name']}' with lowest workload balance."
            if best_team
            else "Default service desk queue."
        ),
    }
