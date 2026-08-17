# Machine Learning

## 1. What the models actually predict

Two LightGBM classifiers are trained. They answer different questions, and only
one of them is a hard problem. Both are reported so nobody has to guess which
number means something.

| | **Upsell model** | **Retention model** |
|---|---|---|
| Target | `Upsell Category == "High"` from the business rule | Observed `Churn` |
| Positive rate | 27.9% | 22.9% |
| Test PR-AUC | 1.0000 | **0.8473** (random = 0.229) |
| Test ROC-AUC | 1.0000 | 0.9409 |
| Test F1 | 1.0000 | 0.8155 |
| Test accuracy | 1.0000 | 0.9166 |
| Honest reading | reproduces a deterministic rule | genuine predictive skill |

### Why the upsell metrics are 1.0, and why that is not a brag

The upsell label is defined by the formula in `ml/config.py`:

```
Total Mins   = Day + Eve + Night + Intl
Base Score   = 80 if TotalMins >= 715 else 35 if >= 600 else 25 if >= 500 else 10
Feature Bonus= 20 if (VoiceMailPlan == 1 and VMailMessage > 30) else 0
Upsell Score = 75 if (CustServCalls >= 4 and Base+Bonus >= 80) else Base+Bonus
Category     = High if >= 75, Medium if >= 45, else Low
```

Every input to that formula is also a model feature. A gradient-boosted tree
ensemble can represent a piecewise-constant threshold rule exactly, so it
recovers the label with no error. **Perfect scores here demonstrate that the
pipeline is wired correctly — they say nothing about real-world difficulty.**
The app states this on the Model Performance page rather than presenting 1.00
as an achievement, per requirement section 4.

### The ablation check

To quantify what is learnable *without* the rule's own drivers, the pipeline
retrains on only the 12 features the formula does not touch:

```
PR-AUC 0.8586 · ROC-AUC 0.9098
```

Still strong — call patterns correlate with total usage — but visibly below
1.0. That gap is the honest measure of how much the primary model is
memorising the rule versus generalising.

### Why a second model at all

Requirement section 4 asks for PR-AUC to be emphasised when the positive class
is small, and section 29 asks for retention protection. A model trained on real
churn outcomes satisfies both: it is a genuinely hard problem with meaningful
metrics, and it feeds the Retention First logic with a real probability rather
than a rule-of-thumb.

---

## 2. Data findings

The supplied `final_cleaned_dataset.csv` has 7,132 rows and 28 columns. Two
inconsistencies were found and resolved before training:

**a. `Total Mins` in the file excludes international minutes.**
The file's `Total Mins` equals `Day + Eve + Night` (verified on 100% of rows).
The specification defines it as `Day + Eve + Night + Intl`. The same applies to
`Total Calls` and `Total Charge`.

**b. The file's `Upsell Score` column cannot be reproduced by the documented rule.**
It contains values (0, 15, 20, 40, 60, 65, 85, 90) the formula cannot emit, and
matches the formula on only 14.6% of rows.

**Resolution:** all derived columns and the label are **recomputed** from the
raw usage fields using the specification's formula, and the file's stale
`Total Mins` / `Upsell Score` / `Upsell Category` columns are discarded. This
keeps the label reproducible for new customers arriving through the prediction
form and bulk upload — which the file's opaque column could not do.

Resulting class balance (Intl included, per spec):

| Category | Count | Share |
|---|---:|---:|
| High | 1,989 | 27.9% |
| Medium | 440 | 6.2% |
| Low | 4,703 | 65.9% |

**c. 704 rows share a phone number** with a different row while every other
attribute differs. The phone number is therefore a shared or reassigned line,
not a primary key. Deduplicating on it would silently discard 10% of real
customers, so `clean_dataset(dedupe_on_id=False)` is the default: exact
duplicate rows are dropped (there are none), repeated phone numbers are
reported as a data-quality warning, and every row gets a surrogate
`CUST#####` id.

---

## 3. Leakage controls (requirement section 40)

Four fields are explicitly excluded from the feature matrix, and the exclusion
list is shipped in `feature_columns.json` and rendered on the Model Performance
page so it is auditable:

| Field | Why excluded |
|---|---|
| `upsell_score` | Deterministic function of the target rule — direct label leakage |
| `upsell_category` | This *is* the target label |
| `churn` | Outcome observed after the upsell window; label of the retention model only, never an upsell feature |
| `phone_number` | Personal identifier, no predictive signal, PII |

---

## 4. Features (30 total)

**18 raw:** `account_length`, `vmail_message`, `day_mins`, `day_calls`,
`day_charge`, `eve_mins`, `eve_calls`, `eve_charge`, `night_mins`,
`night_calls`, `night_charge`, `intl_mins`, `intl_calls`, `intl_charge`,
`custserv_calls`, `area_code`, `international_plan`, `voice_mail_plan`

**12 engineered:** `total_mins`, `total_calls`, `total_charge`,
`avg_mins_per_call`, `intl_usage_ratio`, `service_call_ratio`,
`day_mins_share`, `intl_charge_per_call`, `vmail_intensity`, `charge_per_min`,
`high_usage_flag`, `tenure_years`

Feature engineering lives in one module
(`ml/preprocessing/feature_engineering.py`) imported by **both** the training
pipeline and the FastAPI service, which guarantees train/serve parity — there
is no second implementation that can drift.

---

## 5. Training pipeline

```
Load → Validate → Dedupe → Impute (median) → Engineer → Apply rule label
     → Stratified 64/16/20 split → Train LightGBM → Evaluate
     → SHAP → Save artifacts → Register version
```

Run it with:

```bash
python -m ml.training.train --data data/sample/final_cleaned_dataset.csv
```

### A pitfall worth documenting

Early stopping was originally driven by `average_precision`. Because the upsell
target is perfectly separable, AP reaches 1.0 after a **single tree** — so
training halted at iteration 1 with badly uncalibrated probabilities: every
customer scored below 0.5, and precision/recall collapsed to 0.0 despite a
perfect AUC.

Early stopping now uses `binary_logloss`, which keeps improving while the
probabilities calibrate (598 iterations). This matters because the opportunity
score and the confidence bands consume the probability, not just the ranking.

### Artifacts written to `ml/models/`

| File | Contents |
|---|---|
| `model.joblib` | Trained upsell LGBMClassifier |
| `churn_model.joblib` | Trained retention LGBMClassifier |
| `preprocessor.pkl` | Feature contract + population statistics |
| `feature_columns.json` | Ordered feature list + leakage exclusions |
| `model_metadata.json` | Full model card: metrics, curves, SHAP, ablation, hyperparameters |

The backend loads these **once** at startup (`PredictionService.instance()`).
Nothing is ever trained inside a request.

---

## 6. SHAP explainability

`shap.TreeExplainer` produces per-customer contributions, which are translated
into business sentences by a template dictionary in `ml/config.py`. Three rules
govern the output:

1. **The raw SHAP value is never the primary explanation.** It is returned as
   `raw_value` for auditors, but the UI leads with a sentence.
2. **Direction is carried by words and a sign, not colour alone** — so the chart
   still reads under colour-vision deficiency.
3. **Features that mean nothing to an employee are suppressed** (`area_code`,
   `tenure_years`, `charge_per_min`, `high_usage_flag`).

Example output:

```
Total Monthly Usage    ███████████ + 806 mins
  "Total monthly usage of 806 mins is well above the base-plan allowance,
   so an upgrade would save this customer money."

Service Complaints     ███ − 4
  "4 calls to customer service signal an unresolved problem — push the
   relationship, not the sale."
```

---

## 7. Model vs business priority (requirement section 28)

These are deliberately separate concepts and separate code paths:

- **Model probability** — `LightGBM.predict_proba`. "Is this an upsell candidate?"
- **Opportunity score** — `app/ml/scoring.py`. "Who should we call first?"

```
Opportunity = 0.40·ModelProbability + 0.20·CustomerValue + 0.15·Engagement
            + 0.15·ProductAffinity + 0.10·BusinessPriority   − RetentionPenalty
```

All five weights, both priority thresholds and the retention penalty live in
the `business_rules` table and are editable from Settings by an administrator.
They are **not** hardcoded in React — the frontend never computes a score.

This is why a customer can have a 90% model probability and a Medium priority:
high churn risk, three prior contacts, or low customer value pulls the business
score down even when the model is confident.

---

## 8. Recommendations are rules, not the model

`app/ml/recommender.py` is an ordered rule engine, and it exists for an honest
reason: **the classifier was never trained on an offer catalogue.** Asking it
which plan to sell would be fabrication. Rules are auditable, arguable by an
employee on a call, and carry the reason they fired.

Order (first match wins):

1. Retention risk → *Do Not Upsell Yet — Focus on Retention*
2. Heavy international minutes, no international plan → *International Calling Pack*
3. ≥715 mins + high call count + long tenure → *Family Share Plan*
4. ≥715 mins → *Premium Data Plan*
5. Voicemail plan with >30 messages → *Premium Voicemail Bundle*
6. ≥600 mins, night-heavy → *Night Saver Booster*
7. ≥150 months tenure → *Loyalty Tier Upgrade*
8. Otherwise → *Do Not Upsell Yet — Monitor*

---

## 9. Retraining

```bash
python -m ml.training.train                 # writes new artifacts
# then, as an admin, POST /api/model/reload  (or restart the service)
```

Bump `MODEL_VERSION` in `ml/training/train.py` before retraining so the new run
registers as a distinct version. Exactly one version carries `status = active`.
