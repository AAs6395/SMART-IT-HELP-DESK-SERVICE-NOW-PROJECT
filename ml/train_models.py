"""
ml/train_models.py
------------------
Trains, tunes, evaluates, compares, and persists all ML models for ResolveDesk AI:
1. Ticket Classification (10 categories):
   Compares Logistic Regression, Naive Bayes, Random Forest, SVM, and XGBoost
   (or HistGradientBoosting fallback if xgboost is not installed).
   Selects the best model by validation Macro F1-score and reports held-out test metrics.
2. Priority Prediction (Low, Medium, High, Critical) using text + impact/urgency/service.
3. SLA Breach Prediction (Binary) strictly without post-resolution data leakage.

Saves versioned Joblib artifacts and real measured metrics to ml/artifacts/.
"""

from __future__ import annotations

import os

# Prevent noisy loky/wmic physical-core warning on Windows 11
os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 4))

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import LabelEncoder, OneHotEncoder, StandardScaler
from sklearn.svm import SVC

from ml.data_prep import (
    DATASET_PATH,
    clean_text,
    extract_engineered_features,
    load_and_prepare_dataset,
)

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_VERSION = "v1.0.0"

try:
    from xgboost import XGBClassifier

    HAS_XGBOOST = True
except ImportError:
    HAS_XGBOOST = False


def _oversample_minority(X_df: pd.DataFrame, y_arr: np.ndarray, seed: int = 42) -> tuple[pd.DataFrame, np.ndarray]:
    """Simple random oversampling on training split only to address class imbalance."""
    rng = np.random.default_rng(seed)
    unique, counts = np.unique(y_arr, return_counts=True)
    max_count = int(counts.max())
    indices = []
    for cls, count in zip(unique, counts):
        cls_idx = np.where(y_arr == cls)[0]
        if count < max_count:
            extra = rng.choice(cls_idx, size=max_count - count, replace=True)
            cls_idx = np.concatenate([cls_idx, extra])
        indices.append(cls_idx)
    merged = np.concatenate(indices)
    rng.shuffle(merged)
    return X_df.iloc[merged].reset_index(drop=True), y_arr[merged]


def _evaluate_classifier(model: Any, X_test: Any, y_test: np.ndarray, labels: list[str]) -> dict[str, Any]:
    start = time.perf_counter()
    preds = model.predict(X_test)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    latency_per_sample = elapsed_ms / max(len(y_test), 1)

    roc_auc = None
    if hasattr(model, "predict_proba"):
        try:
            probs = model.predict_proba(X_test)
            if probs.shape[1] == 2:
                roc_auc = round(float(roc_auc_score(y_test, probs[:, 1])), 4)
            else:
                roc_auc = round(float(roc_auc_score(y_test, probs, multi_class="ovr", average="macro")), 4)
        except Exception:
            roc_auc = None

    cm = confusion_matrix(y_test, preds).tolist()
    return {
        "accuracy": round(float(accuracy_score(y_test, preds)), 4),
        "precision": round(float(precision_score(y_test, preds, average="weighted", zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, preds, average="weighted", zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, preds, average="weighted", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_test, preds, average="macro", zero_division=0)), 4),
        "roc_auc": roc_auc,
        "prediction_latency_ms": round(float(latency_per_sample), 4),
        "confusion_matrix": cm,
        "labels": labels,
    }


def _build_text_and_meta_features(df: pd.DataFrame) -> pd.DataFrame:
    eng = extract_engineered_features(df)
    out = pd.DataFrame(
        {
            "clean_text": df["clean_text"].fillna(""),
            "affected_service": df["affected_service"].fillna("General IT"),
            "impact": df["impact"].fillna("Medium"),
            "urgency": df["urgency"].fillna("Medium"),
        },
        index=df.index,
    )
    return pd.concat([out, eng], axis=1)


def train_ticket_classifier(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame) -> dict[str, Any]:
    """Train & compare 5 classifiers for 10-category ticket classification."""
    label_encoder = LabelEncoder()
    y_train = label_encoder.fit_transform(train_df["category"])
    y_val = label_encoder.transform(val_df["category"])
    y_test = label_encoder.transform(test_df["category"])
    labels = list(label_encoder.classes_)

    X_train_text = train_df["clean_text"].fillna("")
    X_val_text = val_df["clean_text"].fillna("")
    X_test_text = test_df["clean_text"].fillna("")

    candidates: dict[str, list[tuple[str, Any]]] = {
        "Logistic Regression": [
            ("C=1.0", LogisticRegression(C=1.0, max_iter=1000, class_weight="balanced", random_state=42)),
            ("C=3.0", LogisticRegression(C=3.0, max_iter=1000, class_weight="balanced", random_state=42)),
        ],
        "Naive Bayes": [
            ("alpha=0.5", ComplementNB(alpha=0.5)),
            ("alpha=1.0", ComplementNB(alpha=1.0)),
        ],
        "Random Forest": [
            ("n=150", RandomForestClassifier(n_estimators=150, max_depth=28, class_weight="balanced", random_state=42, n_jobs=1)),
            ("n=220", RandomForestClassifier(n_estimators=220, max_depth=None, class_weight="balanced", random_state=42, n_jobs=1)),
        ],
        "Support Vector Machine": [
            ("C=1.0", SVC(C=1.0, kernel="linear", probability=True, class_weight="balanced", random_state=42)),
            ("C=2.0", SVC(C=2.0, kernel="linear", probability=True, class_weight="balanced", random_state=42)),
        ],
    }

    if HAS_XGBOOST:
        candidates["XGBoost"] = [
            ("depth=5", XGBClassifier(n_estimators=120, max_depth=5, learning_rate=0.15, eval_metric="mlogloss", random_state=42, n_jobs=1)),
        ]
        xgb_label = "XGBoost"
    else:
        candidates["XGBoost (HistGB Fallback)"] = [
            ("max_iter=80", HistGradientBoostingClassifier(max_iter=80, max_depth=6, learning_rate=0.15, random_state=42)),
        ]
        xgb_label = "XGBoost (HistGB Fallback)"

    comparison: list[dict[str, Any]] = []
    best_model = None
    best_name = ""
    best_val_macro_f1 = -1.0

    for algo_name, tuned_configs in candidates.items():
        best_cfg_pipe = None
        best_cfg_val_f1 = -1.0
        best_cfg_name = ""

        for cfg_name, estimator in tuned_configs:
            max_feats = 1000 if "HistGB" in algo_name else 4500
            tfidf = TfidfVectorizer(ngram_range=(1, 2), max_features=max_feats, sublinear_tf=True)
            if "HistGB" in algo_name:
                # HistGradientBoosting requires dense input
                X_tr_vec = tfidf.fit_transform(X_train_text).toarray()
                X_va_vec = tfidf.transform(X_val_text).toarray()
                estimator.fit(X_tr_vec, y_train)
                val_preds = estimator.predict(X_va_vec)
                pipe = _DenseTextPipeline(tfidf, estimator)
            else:
                pipe = Pipeline([("tfidf", tfidf), ("clf", estimator)])
                pipe.fit(X_train_text, y_train)
                val_preds = pipe.predict(X_val_text)

            val_f1 = float(f1_score(y_val, val_preds, average="macro", zero_division=0))
            if val_f1 > best_cfg_val_f1:
                best_cfg_val_f1 = val_f1
                best_cfg_pipe = pipe
                best_cfg_name = cfg_name

        test_metrics = _evaluate_classifier(best_cfg_pipe, X_test_text, y_test, labels)
        comparison.append(
            {
                "algorithm": algo_name,
                "tuned_params": best_cfg_name,
                "validation_macro_f1": round(best_cfg_val_f1, 4),
                **test_metrics,
            }
        )

        if best_cfg_val_f1 > best_val_macro_f1:
            best_val_macro_f1 = best_cfg_val_f1
            best_model = best_cfg_pipe
            best_name = algo_name

    # Save best model bundle
    artifact_path = ARTIFACTS_DIR / "ticket_classifier.joblib"
    joblib.dump(
        {
            "model": best_model,
            "label_encoder": label_encoder,
            "algorithm": best_name,
            "version": MODEL_VERSION,
            "categories": labels,
        },
        artifact_path,
    )

    return {
        "task": "ticket_classification",
        "best_algorithm": best_name,
        "xgboost_native_installed": HAS_XGBOOST,
        "xgboost_entry_label": xgb_label,
        "validation_macro_f1": round(best_val_macro_f1, 4),
        "comparison": comparison,
        "artifact_path": str(artifact_path.relative_to(ARTIFACTS_DIR.parent.parent)),
    }


class _DenseTextPipeline:
    """Picklable wrapper converting sparse TF-IDF output to dense for HistGradientBoosting."""

    def __init__(self, vectorizer: TfidfVectorizer, estimator: Any) -> None:
        self.vectorizer = vectorizer
        self.estimator = estimator

    def predict(self, texts: Any) -> np.ndarray:
        return self.estimator.predict(self.vectorizer.transform(texts).toarray())

    def predict_proba(self, texts: Any) -> np.ndarray:
        return self.estimator.predict_proba(self.vectorizer.transform(texts).toarray())


def train_priority_predictor(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame) -> dict[str, Any]:
    """Train priority prediction model using text, affected service, impact, urgency, and engineered features."""
    le = LabelEncoder()
    y_train = le.fit_transform(train_df["priority"])
    y_val = le.transform(val_df["priority"])
    y_test = le.transform(test_df["priority"])
    labels = list(le.classes_)

    X_train = _build_text_and_meta_features(train_df)
    X_val = _build_text_and_meta_features(val_df)
    X_test = _build_text_and_meta_features(test_df)

    # Balance training set
    X_train_bal, y_train_bal = _oversample_minority(X_train, y_train)

    num_cols = [
        "text_length", "word_count", "urgency_kw_count", "outage_kw_count",
        "security_kw_count", "impact_num", "urgency_num", "hour_of_day",
        "is_business_hours", "team_backlog",
    ]
    pre = ColumnTransformer(
        transformers=[
            ("text", TfidfVectorizer(ngram_range=(1, 2), max_features=2500), "clean_text"),
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["affected_service", "impact", "urgency"]),
            ("num", StandardScaler(), num_cols),
        ]
    )

    best_pipe = None
    best_val = -1.0
    best_c = 1.0
    for c_val in (0.5, 1.0, 2.0):
        pipe = Pipeline([
            ("pre", pre),
            ("clf", LogisticRegression(C=c_val, max_iter=1000, class_weight="balanced", random_state=42)),
        ])
        pipe.fit(X_train_bal, y_train_bal)
        val_f1 = float(f1_score(y_val, pipe.predict(X_val), average="macro", zero_division=0))
        if val_f1 > best_val:
            best_val = val_f1
            best_pipe = pipe
            best_c = c_val

    metrics = _evaluate_classifier(best_pipe, X_test, y_test, labels)
    artifact_path = ARTIFACTS_DIR / "priority_predictor.joblib"
    joblib.dump(
        {
            "model": best_pipe,
            "label_encoder": le,
            "algorithm": f"LogisticRegression (C={best_c})",
            "version": MODEL_VERSION,
            "priorities": labels,
        },
        artifact_path,
    )
    return {
        "task": "priority_prediction",
        "algorithm": f"LogisticRegression (C={best_c})",
        "validation_macro_f1": round(best_val, 4),
        **metrics,
        "artifact_path": str(artifact_path.relative_to(ARTIFACTS_DIR.parent.parent)),
    }


def train_sla_breach_predictor(train_df: pd.DataFrame, val_df: pd.DataFrame, test_df: pd.DataFrame) -> dict[str, Any]:
    """
    Train SLA breach binary predictor using ONLY prediction-time features
    (no post-resolution data leakage).
    """
    def make_sla_features(df: pd.DataFrame) -> pd.DataFrame:
        eng = extract_engineered_features(df)
        base = pd.DataFrame(
            {
                "category": df["category"].fillna("Other issues"),
                "priority": df["priority"].fillna("Medium"),
                "affected_service": df["affected_service"].fillna("General IT"),
            },
            index=df.index,
        )
        return pd.concat([base, eng], axis=1)

    X_train = make_sla_features(train_df)
    X_val = make_sla_features(val_df)
    X_test = make_sla_features(test_df)

    y_train = train_df["sla_breached"].astype(int).to_numpy()
    y_val = val_df["sla_breached"].astype(int).to_numpy()
    y_test = test_df["sla_breached"].astype(int).to_numpy()

    num_cols = [
        "text_length", "word_count", "urgency_kw_count", "outage_kw_count",
        "security_kw_count", "impact_num", "urgency_num", "hour_of_day",
        "is_business_hours", "team_backlog",
    ]
    pre = ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore"), ["category", "priority", "affected_service"]),
            ("num", StandardScaler(), num_cols),
        ]
    )

    best_pipe = None
    best_val_f1 = -1.0
    best_algo = ""
    candidates = [
        ("RandomForestClassifier", RandomForestClassifier(n_estimators=180, max_depth=10, class_weight="balanced", random_state=42)),
        ("LogisticRegression", LogisticRegression(C=1.0, max_iter=1000, class_weight="balanced", random_state=42)),
    ]
    for name, clf in candidates:
        pipe = Pipeline([("pre", pre), ("clf", clf)])
        pipe.fit(X_train, y_train)
        val_f1 = float(f1_score(y_val, pipe.predict(X_val), average="macro", zero_division=0))
        if val_f1 > best_val_f1:
            best_val_f1 = val_f1
            best_pipe = pipe
            best_algo = name

    metrics = _evaluate_classifier(best_pipe, X_test, y_test, ["On-Track (0)", "Breach Risk (1)"])
    artifact_path = ARTIFACTS_DIR / "sla_breach_predictor.joblib"
    joblib.dump(
        {
            "model": best_pipe,
            "algorithm": best_algo,
            "version": MODEL_VERSION,
            "features_used": list(X_train.columns),
        },
        artifact_path,
    )
    return {
        "task": "sla_breach_prediction",
        "algorithm": best_algo,
        "validation_macro_f1": round(best_val_f1, 4),
        "leakage_guard": "Strictly uses prediction-time features only (no resolution timestamps or notes).",
        **metrics,
        "artifact_path": str(artifact_path.relative_to(ARTIFACTS_DIR.parent.parent)),
    }


def run_training_pipeline() -> dict[str, Any]:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    dataset_info = load_and_prepare_dataset(DATASET_PATH, force_regenerate=True)
    train_df = dataset_info["train_df"]
    val_df = dataset_info["val_df"]
    test_df = dataset_info["test_df"]

    cls_report = train_ticket_classifier(train_df, val_df, test_df)
    prio_report = train_priority_predictor(train_df, val_df, test_df)
    sla_report = train_sla_breach_predictor(train_df, val_df, test_df)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_version": MODEL_VERSION,
        "dataset": {
            "path": str(DATASET_PATH.relative_to(ARTIFACTS_DIR.parent.parent)),
            "note": "Clearly-labelled synthetic enterprise ITSM dataset with pre-split deduplication.",
            "raw_rows": dataset_info["raw_count"],
            "deduplicated_rows": dataset_info["dedup_count"],
            "duplicates_removed_before_split": dataset_info["duplicates_removed"],
            "train_rows": len(train_df),
            "validation_rows": len(val_df),
            "test_rows": len(test_df),
        },
        "ticket_classification": cls_report,
        "priority_prediction": prio_report,
        "sla_breach_prediction": sla_report,
    }

    report_path = ARTIFACTS_DIR / "evaluation_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    registry = [
        {
            "model_name": "ticket_classifier",
            "algorithm": cls_report["best_algorithm"],
            "version": MODEL_VERSION,
            "artifact_path": cls_report["artifact_path"],
            "metrics": next(
                (m for m in cls_report["comparison"] if m["algorithm"] == cls_report["best_algorithm"]), {}
            ),
        },
        {
            "model_name": "priority_predictor",
            "algorithm": prio_report["algorithm"],
            "version": MODEL_VERSION,
            "artifact_path": prio_report["artifact_path"],
            "metrics": {
                "accuracy": prio_report["accuracy"],
                "macro_f1": prio_report["macro_f1"],
                "f1_score": prio_report["f1_score"],
                "roc_auc": prio_report["roc_auc"],
                "prediction_latency_ms": prio_report["prediction_latency_ms"],
            },
        },
        {
            "model_name": "sla_breach_predictor",
            "algorithm": sla_report["algorithm"],
            "version": MODEL_VERSION,
            "artifact_path": sla_report["artifact_path"],
            "metrics": {
                "accuracy": sla_report["accuracy"],
                "macro_f1": sla_report["macro_f1"],
                "f1_score": sla_report["f1_score"],
                "roc_auc": sla_report["roc_auc"],
                "prediction_latency_ms": sla_report["prediction_latency_ms"],
            },
        },
    ]
    (ARTIFACTS_DIR / "model_registry.json").write_text(json.dumps(registry, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    summary = run_training_pipeline()
    print(json.dumps({
        "dataset": summary["dataset"],
        "best_classifier": summary["ticket_classification"]["best_algorithm"],
        "classifier_comparison": [
            {k: row[k] for k in ("algorithm", "validation_macro_f1", "accuracy", "macro_f1", "roc_auc", "prediction_latency_ms")}
            for row in summary["ticket_classification"]["comparison"]
        ],
        "priority": {k: summary["priority_prediction"][k] for k in ("algorithm", "accuracy", "macro_f1", "roc_auc")},
        "sla": {k: summary["sla_breach_prediction"][k] for k in ("algorithm", "accuracy", "macro_f1", "roc_auc")},
    }, indent=2))
