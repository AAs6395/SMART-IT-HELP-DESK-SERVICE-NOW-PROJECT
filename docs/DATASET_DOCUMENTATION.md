# Dataset Documentation — ResolveDesk AI

## Overview

- **File**: `ml/data/it_tickets_dataset.csv`
- **Generator & Preprocessor**: `ml/data_prep.py`
- **Labeling Transparency**: Clearly labelled as a synthetic enterprise ITSM demonstration dataset (`data_source = "synthetic_demo_v1"`). No external dataset metrics are fabricated.

## Schema

| Column | Type | Description |
|---|---|---|
| `ticket_id` | string | Synthetic identifier (`SYN-00001` .. `SYN-01625`) |
| `title` | string | Short incident summary |
| `description` | string | Paraphrased multi-sentence incident description |
| `category` | string | One of the 10 enterprise IT categories |
| `priority` | string | `Low`, `Medium`, `High`, or `Critical` |
| `affected_service` | string | Impacted IT system (with ~3% missing values for imputation testing) |
| `impact` | string | `Low`–`Critical` (with ~2% missing values for imputation testing) |
| `urgency` | string | `Low`–`Critical` (with ~2% missing values for imputation testing) |
| `hour_of_day` | int | Creation hour (`0`–`23`) |
| `team_backlog` | int | Open queue size at ticket creation time |
| `sla_breached` | int (`0`/`1`) | Binary SLA breach target |

## Data Hygiene & Anti-Leakage Guarantees

1. **Missing Value Handling**: Rows missing text or labels are dropped; missing `affected_service`, `impact`, and `urgency` are imputed deterministically (`General IT`, `Medium`).
2. **Pre-Split Deduplication**: A SHA-256 fingerprint of normalized `(title || description)` is computed and deduplicated **before** `train_test_split`. Out of `1,625` raw rows, `25` intentional duplicates are removed leaving `1,600` unique records (`1,120` train / `240` validation / `240` test).
3. **Zero Split Overlap**: `ml/data_prep.py` asserts `train_hashes.isdisjoint(val_hashes)`, `train_hashes.isdisjoint(test_hashes)`, and `val_hashes.isdisjoint(test_hashes)`.
4. **SLA Prediction Leakage Prevention**: Only prediction-time features (`category`, `priority`, `affected_service`, `impact`, `urgency`, `hour_of_day`, `team_backlog`, text length/keywords) are passed to the SLA breach predictor—never post-resolution fields.
