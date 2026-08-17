# API Reference

Base URL: `http://localhost:8000/api`
Interactive docs (Swagger UI): <http://localhost:8000/docs>

56 endpoints. Every route except `/api/health` and `/api/auth/login` requires
`Authorization: Bearer <token>`, and every route enforces role permissions
server-side.

---

## Authentication

### `POST /api/auth/login`

```json
{ "username": "analyst", "password": "Analyst@123" }
```

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 28800,
  "user": { "id": 2, "username": "analyst", "email": "analyst@telecom.local",
            "full_name": "Priya Sharma", "role": "analyst", "is_active": true },
  "permissions": ["dashboard:view", "customers:view", "predict:run", "..."],
  "navigation": ["dashboard", "prediction", "high-potential", "outreach",
                 "explorer", "bulk-upload", "data-quality",
                 "model-performance", "reports"]
}
```

The **role is read from the database and signed into the token** — a client
cannot assert its own role. `navigation` drives the sidebar, so the frontend
never hardcodes which pages a role may see.

Unknown username and wrong password both return `401` with the same message, so
the endpoint cannot be used to enumerate users.

| Endpoint | Purpose |
|---|---|
| `POST /api/auth/login` | Sign in |
| `GET /api/auth/me` | Re-hydrate a session on refresh (issues a fresh token) |
| `POST /api/auth/logout` | Audit the sign-out |

---

## Prediction

### `POST /api/predict`

Requires `predict:run`. Validates ranges *and* cross-field rules (voicemail
messages cannot be > 0 without a voicemail plan).

```json
{
  "customer_id": "CUST1024", "account_length": 128, "area_code": 415,
  "international_plan": 0, "voice_mail_plan": 1, "vmail_message": 35,
  "day_mins": 265.1, "day_calls": 110, "day_charge": 45.07,
  "eve_mins": 197.4, "eve_calls": 99, "eve_charge": 16.78,
  "night_mins": 244.7, "night_calls": 91, "night_charge": 11.01,
  "intl_mins": 10.0, "intl_calls": 3, "intl_charge": 2.7,
  "custserv_calls": 1
}
```

Response (abridged — real values from the model, nothing hardcoded):

```json
{
  "customer_id": "CUST1024",
  "prediction": "Upsell",
  "probability": 0.9998,
  "confidence": "High",
  "rule_upsell_score": 100,
  "rule_upsell_category": "High",
  "opportunity_score": 90.2,
  "priority": "High",
  "score_components": {
    "model_probability": 99.98, "customer_value": 100.0, "engagement": 76.3,
    "product_affinity": 100.0, "business_priority": 100.0,
    "weights": { "model_probability": 0.4, "customer_value": 0.2,
                 "engagement": 0.15, "product_affinity": 0.15,
                 "business_priority": 0.1 },
    "raw_before_penalty": 94.19, "retention_penalty": 0.0
  },
  "top_factors": [
    {
      "feature": "total_mins", "label": "Total Monthly Usage",
      "impact": "positive",
      "explanation": "Total monthly usage of 717 mins is well above the base-plan allowance, so an upgrade would save this customer money.",
      "value": 717.2, "display_value": "717 mins",
      "weight": 100.0, "raw_value": 0.8287
    }
  ],
  "retention_status": "Low Risk",
  "retention_reasons": ["No service complaints or churn signals on this account."],
  "churn_probability": 0.0512,
  "offer_code": "FAMILY_PLAN",
  "recommended_offer": "Family Share Plan",
  "offer_category": "Premium Plan",
  "monthly_price": 1299,
  "recommended_action": "Offer Family Share Plan",
  "recommendation_reason": "717 minutes across 303 calls and 128 months of tenure — a usage pattern consistent with multiple people on one line. A shared bundle is cheaper for them and higher revenue for us.",
  "alternatives": [{ "offer_code": "PREMIUM_DATA", "name": "Premium Unlimited Plan", "category": "Premium Plan" }],
  "model_version": "1.0.0"
}
```

`weight` is a 0–100 bar length for the SHAP chart. `raw_value` is the actual
SHAP contribution, kept for auditors but never shown as the primary
explanation.

| Endpoint | Purpose |
|---|---|
| `POST /api/predict` | Score a manually-entered customer |
| `GET /api/predict/customer/{id}?refresh=false` | Stored prediction, or re-score with `refresh=true` |
| `POST /api/predict/simulate` | What-if analysis |

### `POST /api/predict/simulate`

```json
{ "customer_id": "CUST04463", "overrides": { "custserv_calls": 0 } }
```

Returns `before`, `after` and a `delta` block flagging whether priority,
recommendation or retention status changed. Unknown override fields are
rejected with 422.

---

## Customers

| Endpoint | Purpose |
|---|---|
| `GET /api/customers` | Paginated explorer with filters |
| `GET /api/customers/queue` | Contact Priority Queue (adds `rank`) |
| `GET /api/customers/{id}` | Full profile, prediction, contact state, history |
| `GET /api/customers/filters` | Dropdown options from real data |
| `POST /api/customers/assign` | Assign customers to an employee (manager/admin) |

Query parameters for `GET /api/customers`:
`search`, `priority`, `segment`, `outreach_status`, `retention`, `offer`,
`min_probability`, `uncontacted_only`, `mine_only`, `page`, `page_size`,
`sort_by`, `sort_dir`.

An Outreach Employee is silently scoped to their own assigned customers, and
gets `403` on a customer assigned to someone else.

---

## Outreach

### `POST /api/outreach`

```json
{
  "customer_id": "CUST04463", "outcome": "Interested", "channel": "Call",
  "offer_presented": "International Calling Pack",
  "notes": "Interested, wants to compare with a competitor.",
  "followup_date": "2026-08-25", "override_cooldown": false
}
```

Outcomes: `Interested`, `Accepted`, `Rejected`, `Not Reachable`,
`Call Back Later`, `Already Has Similar Plan`, `Not Eligible`,
`Retention Required`.

**Contact fatigue** returns `409` when the customer is inside a cooldown:

```json
{ "detail": "Customer contacted 0 days ago (Interested). Next recommended contact in 6 days." }
```

Only a manager or admin may set `override_cooldown: true`; anyone else gets
`403`.

| Endpoint | Purpose |
|---|---|
| `POST /api/outreach` | Record an outcome, advance fatigue counters |
| `GET /api/outreach/{customer_id}` | Contact status + full history |
| `GET /api/outreach/followups/due` | Due and overdue follow-ups |
| `POST /api/outreach/followups/{id}/complete` | Close a follow-up |
| `GET /api/outreach/performance/team` | Per-employee conversion (managers) |

---

## Dashboard

All nine endpoints aggregate in SQL — no numbers are computed in React.

| Endpoint | Returns |
|---|---|
| `GET /api/dashboard/summary` | 14 KPIs |
| `GET /api/dashboard/priority-distribution` | Donut data (priority + prediction) |
| `GET /api/dashboard/probability-distribution` | Histogram bins |
| `GET /api/dashboard/segments` | Segment counts + averages |
| `GET /api/dashboard/engagement-track` | Win-Now / Steady Growth / Retention First / Monitor |
| `GET /api/dashboard/offers` | Customers per recommended offer |
| `GET /api/dashboard/outreach-status` | Workflow funnel |
| `GET /api/dashboard/activity?days=45` | Outreach trend |
| `GET /api/alerts` | Live alert centre |

---

## Data

| Endpoint | Purpose |
|---|---|
| `POST /api/data/upload/preview` | Validate, profile and preview — writes nothing |
| `POST /api/data/upload/process?upload_token=…` | Score the previewed file |
| `GET /api/data/results/{filename}` | Download predictions CSV |
| `GET /api/data/template` | Correctly-shaped CSV template |
| `GET /api/data/quality` | Live quality profile + upload history |

Upload is a deliberate two-step: nothing is scored or stored until a human has
seen the validation summary. Files are limited to 25 MB and `.csv`/`.xlsx`.
Result downloads reject any filename containing a path component.

---

## Model

| Endpoint | Purpose |
|---|---|
| `GET /api/model/status` | Version, algorithm, dataset sizes, readiness |
| `GET /api/model/metrics` | Both targets, curves, ablation, leakage exclusions |
| `GET /api/model/explain` | Global SHAP summary in business language |
| `GET /api/model/versions` | Version registry |
| `GET /api/model/metrics/{version_id}` | Metrics for one version |
| `POST /api/model/versions/{id}/activate` | Promote a version (admin) |
| `POST /api/model/reload` | Hot-reload retrained artifacts (admin) |

`GET /api/model/metrics` returns `upsell` and `retention` blocks side by side,
plus a `honesty_note` explaining why the upsell metrics are 1.0. Returns `503`
if artifacts are missing — never fabricated numbers.

---

## Reports

| Endpoint | Purpose |
|---|---|
| `GET /api/reports/summary` | Live portfolio + outreach + model summary |
| `POST /api/reports/generate` | Snapshot and persist a report |
| `GET /api/reports` | List generated reports |
| `GET /api/reports/{id}/download?format=pdf\|excel` | Download |
| `GET /api/reports/schedule/config` | Email delivery config — **no credentials** |

The schedule endpoint returns only a boolean `configured` flag. API keys never
leave the server.

---

## Administration

| Endpoint | Role |
|---|---|
| `GET/POST /api/users`, `PATCH /api/users/{id}/status` | Admin |
| `GET /api/users/employees` | Admin, Manager |
| `GET /api/audit` | Admin |
| `GET /api/settings/rules` | Any authenticated |
| `PUT /api/settings/rules` | Admin |
| `GET /api/notifications`, `POST .../read`, `POST .../read-all` | Any authenticated |

`PUT /api/settings/rules` validates that opportunity weights sum to 1.0 and
re-binds the live scorer immediately.

---

## Errors

| Status | Meaning |
|---|---|
| 400 | Malformed request (e.g. invalid filename) |
| 401 | Missing, invalid or expired token |
| 403 | Authenticated but the role lacks permission |
| 404 | Resource not found |
| 409 | Conflict — contact cooldown, duplicate username |
| 413 | Upload exceeds the size limit |
| 415 | Unsupported file type |
| 422 | Validation failed |
| 500 | Server error (details logged, never returned) |
| 503 | Model artifacts unavailable — run the training pipeline |

Validation errors are returned field-by-field so the UI can highlight inputs:

```json
{
  "detail": "Please correct the highlighted fields.",
  "errors": [
    { "field": "day_mins", "message": "Input should be less than or equal to 500" },
    { "field": "vmail_message", "message": "Value error, Voicemail messages cannot be greater than zero when the customer has no voicemail plan." }
  ]
}
```
