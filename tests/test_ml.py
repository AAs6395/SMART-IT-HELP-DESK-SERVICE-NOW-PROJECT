"""
tests/test_ml.py
----------------
Unit tests for dataset preparation, leakage prevention, ML classification,
priority prediction with human-review gates, sentiment analysis, SLA prediction,
duplicate detection, and team assignment recommendation.
"""

from ml.data_prep import CATEGORIES, load_and_prepare_dataset
from ml.inference import (
    analyze_sentiment,
    detect_duplicate_tickets,
    predict_category,
    predict_priority,
    predict_sla_breach,
    recommend_assignment,
)


def test_dataset_deduplication_and_zero_split_leakage():
    data = load_and_prepare_dataset()
    assert data["duplicates_removed"] >= 25
    train_hashes = set(data["train_df"]["text_hash"])
    val_hashes = set(data["val_df"]["text_hash"])
    test_hashes = set(data["test_df"]["text_hash"])
    assert train_hashes.isdisjoint(val_hashes)
    assert train_hashes.isdisjoint(test_hashes)
    assert val_hashes.isdisjoint(test_hashes)
    assert set(data["train_df"]["category"]).issubset(set(CATEGORIES))


def test_category_and_priority_inference():
    cls = predict_category(
        "Corporate VPN disconnects every 10 minutes",
        "VPN client drops connection with gateway timeout errors.",
    )
    assert cls["predicted_category"] == "Network issues"
    assert 0.0 <= cls["confidence"] <= 1.0

    prio = predict_priority(
        "Ransomware detected on file server",
        "Production down and all users affected by .locked files.",
        affected_service="File Server",
        impact="Critical",
        urgency="Critical",
    )
    assert prio["predicted_priority"] == "Critical"
    assert prio["requires_human_review"] is True


def test_sentiment_is_advisory_and_sla_prediction_runs():
    sent = analyze_sentiment("This is terrible and unacceptable! Still broken for days!")
    assert sent["is_frustrated"] is True
    assert "does not determine priority alone" in sent["advisory_note"]

    sla = predict_sla_breach(
        title="PostgreSQL pool exhausted",
        description="Production connection limit reached",
        category="Database issues",
        priority="Critical",
        team_backlog=18,
    )
    assert 0.0 <= sla["breach_probability"] <= 1.0
    assert sla["risk_tier"] in {"Low", "Medium", "High"}


def test_duplicate_detection_and_team_assignment():
    existing = [
        {
            "id": 1,
            "ticket_number": "TKT-1001",
            "title": "Corporate VPN disconnects every 10 minutes",
            "description": "VPN drops repeatedly with timeout errors",
            "status": "Open",
            "category_name": "Network issues",
        }
    ]
    matches = detect_duplicate_tickets("VPN disconnects every 10 minutes timeout", existing, threshold=0.35)
    assert len(matches) == 1
    assert matches[0]["ticket_number"] == "TKT-1001"

    teams = [
        {"id": 1, "name": "Network Ops", "specialization": "Network issues", "skills": ["vpn", "dns"], "max_capacity": 20, "active_tickets": 2, "is_active": True},
        {"id": 2, "name": "Service Desk", "specialization": "Hardware issues", "skills": ["laptop"], "max_capacity": 20, "active_tickets": 10, "is_active": True},
    ]
    engineers = [
        {"id": 10, "name": "Maria", "team_id": 1, "skills": ["vpn"], "active_tickets": 1, "is_active": True}
    ]
    rec = recommend_assignment("Network issues", teams, engineers)
    assert rec["recommended_team_id"] == 1
    assert rec["recommended_engineer_id"] == 10
