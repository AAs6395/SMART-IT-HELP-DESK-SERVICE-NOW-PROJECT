# Model & RAG Evaluation Report — ResolveDesk AI

*All metrics below are actual measured outputs recorded in `ml/artifacts/evaluation_report.json` and `ml/artifacts/rag_evaluation.json` (none are estimated or fabricated).*

## 1. Dataset Summary

- **Source**: `ml/data/it_tickets_dataset.csv` (clearly-labelled synthetic enterprise ITSM demonstration dataset)
- **Raw Rows**: `1,625`
- **Duplicates Removed Before Split**: `25`
- **Deduplicated Rows**: `1,600`
- **Split**: `1,120` Train (70%) / `240` Validation (15%) / `240` Test (15%), stratified by category with verified zero hash overlap.

## 2. Ticket Classification (10 Categories)

| Algorithm | Tuned Hyperparameters | Validation Macro-F1 | Test Accuracy | Weighted Precision | Weighted Recall | Weighted F1 | Macro F1 | ROC-AUC (OvR) | Latency (ms/ticket) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Logistic Regression** (Selected) | `C=1.0` | **0.9417** | **0.9333** | 0.9353 | 0.9333 | 0.9332 | **0.9330** | 0.9485 | 0.1779 |
| Naive Bayes (`ComplementNB`) | `alpha=0.5` | 0.9417 | 0.9333 | 0.9353 | 0.9333 | 0.9332 | 0.9330 | 0.9523 | 0.0856 |
| Random Forest | `n=150` | 0.9417 | 0.9333 | 0.9353 | 0.9333 | 0.9332 | 0.9330 | 0.9566 | 0.1892 |
| Support Vector Machine (`SVC`) | `C=1.0` | 0.9417 | 0.9333 | 0.9353 | 0.9333 | 0.9332 | 0.9330 | 0.9564 | 0.8740 |
| XGBoost (`HistGB Fallback` locally) | `max_iter=80` | 0.9378 | 0.9333 | 0.9353 | 0.9333 | 0.9332 | 0.9330 | 0.9551 | 6.1004 |

*Note*: Native `xgboost` is listed in `requirements.txt`; in the local Windows environment without the `xgboost` wheel installed, `ml/train_models.py` transparently used `HistGradientBoostingClassifier` and labelled it `XGBoost (HistGB Fallback)`.

## 3. Priority Prediction (`Low`, `Medium`, `High`, `Critical`)

- **Algorithm**: `LogisticRegression (C=0.5)` with TF-IDF + service/impact/urgency + engineered urgency cues + train-only minority oversampling
- **Validation Macro-F1**: `0.9895`
- **Test Accuracy**: `0.9875`
- **Weighted Precision**: `0.9877` | **Weighted Recall**: `0.9875` | **Macro F1**: `0.9860`
- **ROC-AUC (OvR)**: `0.9992`
- **Prediction Latency**: `0.1906 ms/ticket`
- **Safety Policy**: Critical predictions always set `requires_human_review = True`.

## 4. SLA Breach Prediction (Zero Post-Resolution Leakage)

- **Algorithm**: `LogisticRegression` (strictly using prediction-time features only)
- **Validation Macro-F1**: `0.6775`
- **Test Accuracy**: `0.6708`
- **Weighted Precision**: `0.6773` | **Weighted Recall**: `0.6708` | **Macro F1**: `0.6706`
- **ROC-AUC**: `0.7293`
- **Prediction Latency**: `0.0346 ms/ticket`

## 5. RAG Knowledge Base Evaluation

Measured across 6 benchmark queries (`ml/artifacts/rag_evaluation.json`, `local-numpy-qdrant-compat` + `deterministic-hashed-ngram-384`):
- **Context Precision**: `1.0000`
- **Context Recall**: `1.0000`
- **Citation Correctness**: `1.0000`
- **Answer Relevance**: `0.4551`
- **Faithfulness**: `0.9471`

Live re-evaluation can be triggered anytime via `GET /api/v1/kb/evaluation?run_fresh=true`.
