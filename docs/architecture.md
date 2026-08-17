# Telecom Upsell Intelligence Platform — System Architecture

## 1. Executive summary

This platform helps a telecom team decide **which customers to contact, which
offer to make, and why**. It combines customer data, machine-learning models,
business rules, and outreach tracking in one secured web application.

In plain language:

> **Understand the customer → predict opportunity and churn risk → explain the
> result → recommend an offer → prioritize outreach → record the outcome.**

The system is a **modular three-tier application with a separate background
worker and offline ML training pipeline**. This keeps it easy to operate while
allowing heavy batch workloads to scale independently.

## 2. Architecture at a glance

```mermaid
flowchart LR
    U[Business users] -->|HTTPS| W[React web application]
    W -->|REST API + JWT| A[FastAPI application]
    A --> AUTH[Authentication and RBAC]
    A --> S[Customer, outreach and reporting services]
    A --> P[Prediction service]
    P --> M[(Versioned model artifacts)]
    P --> B[Scoring, retention and offer rules]
    A --> DB[(MySQL)]
    A -->|Queue bulk jobs| R[(Redis)]
    R --> C[Celery worker]
    C --> M
    C --> DB
    C --> F[(Upload and result storage)]
    D[Historical data] --> T[Offline ML training]
    T --> M
```

| Building block | Responsibility | Technology |
|---|---|---|
| Web application | Dashboards, customers, predictions, outreach and administration | React, Vite, Tailwind, Recharts |
| Application API | Validation, authorization and business workflows | FastAPI, Pydantic |
| Intelligence layer | Prediction, churn assessment, explanations and recommendations | LightGBM, scikit-learn, SHAP |
| Data layer | Operational data, history, rules, reports and audits | SQLAlchemy, MySQL |
| Background processing | Large-file validation and batch scoring | Celery, Redis |

Training is separate from the live application. The API loads approved model
artifacts at startup and never trains a model inside a user request.

## 3. Component responsibilities

### Web application

The browser provides pages for dashboards, customer exploration, prediction,
bulk upload, model performance, outreach, reports and settings. One Axios
client calls `/api`, attaches the JWT and normalizes errors.

The frontend contains no model formulas, database credentials or authoritative
permissions. Its route guards improve user experience; API checks provide the
actual security.

### FastAPI application

The API is the central coordinator. Routes are grouped by authentication,
dashboard, customers, prediction, outreach, data, model management, reports,
catalog and administration.

```text
HTTP request
  → authentication and permission check
  → Pydantic validation
  → service/workflow logic
  → ML and business rules when required
  → SQLAlchemy transaction
  → typed response and audit event
```

Model artifacts are loaded once on application startup. The API also converts
failures into readable responses and logs slow requests.

### Intelligence layer

The platform separates predictions from business decisions:

| Decision | Mechanism | Meaning |
|---|---|---|
| Upsell prediction | LightGBM classifier | Is this customer an upsell candidate? |
| Churn assessment | Churn model + retention rules | Should retention come before selling? |
| Opportunity score | Weighted 0–100 business score | Who should be contacted first? |
| Explanation | SHAP factors in readable language | What influenced the result? |
| Recommendation | Catalog and rules engine | Which offer fits, and why? |

A high model probability does not automatically trigger outreach. Customer
value, product fit, retention risk, engagement and recent contact history also
affect the final action. Training and serving share feature engineering to
prevent inconsistent calculations.

### Background worker

Interactive predictions run in the API. Large CSV/XLSX jobs run in Celery so
batch scoring and SHAP calculations do not block web traffic. The worker:

1. reads and validates the upload;
2. cleans and prepares its data;
3. produces predictions and explanations;
4. stores immutable outputs and quality results;
5. creates a downloadable file; and
6. marks the job completed or failed.

Redis transports jobs and task state. MySQL remains the authoritative business
data store.

### Data layer

| Domain | Main records |
|---|---|
| Identity | roles, users |
| Customer intelligence | customers, predictions, prediction outputs, segments |
| Sales operations | outreach records, follow-ups, contact state, recommendations |
| Model governance | model versions, metrics, business rules |
| Data operations | uploads, data-quality reports |
| Governance | audit logs, generated reports |

Key choices:

- Every scoring event is retained; `is_current` identifies the latest one.
- Outreach saves feature and prediction snapshots from the time of contact.
- Contact state enforces cooldowns and prevents excessive outreach.
- Only masked phone data and a lookup hash are persisted.
- JSON fields hold naturally flexible explanations and score components.

## 4. Key flows

### Sign-in and authorization

```mermaid
sequenceDiagram
    actor User
    participant UI as React UI
    participant API as FastAPI
    participant DB as MySQL
    User->>UI: Enter credentials
    UI->>API: POST /api/auth/login
    API->>DB: Find user and role
    API->>API: Verify bcrypt password
    API-->>UI: JWT, permissions and navigation
    UI->>API: Request with Bearer token
    API->>API: Validate token and permission
    API-->>UI: Result or 401/403
```

### Predicting one customer

1. Authenticate the user and check prediction permission.
2. Validate feature values with Pydantic.
3. Apply shared preprocessing.
4. Run upsell and churn models.
5. Generate SHAP explanation factors.
6. Evaluate retention rules.
7. Calculate opportunity priority.
8. Select an explainable offer and action.
9. Store prediction history and an audit event.
10. Return probability, priority, reasons and next action.

### Bulk upload

```mermaid
sequenceDiagram
    actor Analyst
    participant API as FastAPI
    participant DB as MySQL
    participant Q as Redis
    participant W as Celery worker
    participant S as File storage
    Analyst->>API: Upload CSV/XLSX
    API->>API: Validate type, size and schema
    API->>S: Save upload
    API->>DB: Create upload job
    API->>Q: Enqueue job
    API-->>Analyst: 202 + upload ID
    Q->>W: Deliver job
    W->>S: Read upload and write result
    W->>DB: Save quality report and outputs
    Analyst->>API: Poll status / download result
```

## 5. Security and governance

| Concern | Control |
|---|---|
| Authentication | JWT access tokens with configurable expiry |
| Passwords | bcrypt hashing |
| Authorization | Role permissions enforced on API endpoints |
| Input safety | Pydantic validation and upload type/size limits |
| Database safety | SQLAlchemy parameterization |
| Browser access | Explicit CORS origin allowlist |
| Secrets | Environment configuration; required JWT secret in production |
| PII | Masked phone data and keyed lookup hashes |
| Accountability | Append-only audits and versioned predictions |
| Model governance | Stored versions, metrics and controlled activation/reload |

Production traffic should use HTTPS. MySQL, Redis and object storage should be
private, and credentials should come from a managed secret store.

## 6. Recommended production deployment

```mermaid
flowchart TB
    U[Corporate users] --> L[DNS, TLS and load balancer]
    L --> FE[Static React app / CDN]
    L --> A1[FastAPI instance 1]
    L --> A2[FastAPI instance 2]
    A1 --> DB[(Managed MySQL + backups)]
    A2 --> DB
    A1 --> R[(Managed Redis)]
    A2 --> R
    R --> W[Celery worker pool]
    W --> DB
    W --> O[(Private object storage)]
    A1 --> O
    A2 --> O
    A1 --> OBS[Logs, metrics and alerts]
    A2 --> OBS
    W --> OBS
```

Recommended boundaries:

- Serve the compiled frontend from a CDN/static host.
- Run at least two stateless API instances behind a load balancer.
- Scale Celery workers separately from the API.
- Use managed MySQL with backups and point-in-time recovery.
- Replace local upload/result folders with private object storage.
- Use authenticated, encrypted managed Redis.
- Centralize structured logs, metrics, traces and alerts.
- Run schema migrations once as a controlled deployment step.

## 7. Scalability and reliability

- **More users:** add stateless API instances.
- **More uploads:** add Celery workers.
- **More reads:** tune indexes and cache measured dashboard bottlenecks.
- **Larger files:** stream to object storage and process in chunks.
- **More models:** keep artifacts in a versioned registry/object store.

Monitor API latency and errors, slow database queries, Redis health, queue
length, job failures, model readiness, prediction distributions, conversion
rates and retention-first rates.

Expose separate checks for process **liveness**, dependency-aware **readiness**
and worker/queue health.

## 8. Important architecture decisions

### Modular monolith, not microservices

The API deploys as one application but is divided internally into routes,
services, ML, authorization and persistence. This keeps releases and
transactions simple. Celery is separate because batch scoring has a genuinely
different scaling profile. Split further only when measured scale or independent
team ownership requires it.

### MySQL as the system of record

Customers, assignments, outreach and audit events require relationships and
transactions, so a relational database is the right core store. JSON is limited
to flexible model explanations and configuration.

### Rules separate from predictions

ML estimates likelihood; business rules decide the operational action. This
makes recommendations understandable and lets governed rule changes happen
without model retraining.

## 9. Improvement roadmap

| Priority | Improvement | Why |
|---|---|---|
| P0 | Managed MySQL, Redis, object storage and secrets | Removes single-host and credential risk |
| P0 | Automated backend, frontend, migration and end-to-end tests | Prevents unsafe releases |
| P0 | Restore tests, retention policies and incident runbooks | Makes recovery verifiable |
| P1 | Structured logs, metrics, traces and alerting | Makes failures visible |
| P1 | Separate liveness and readiness probes | Prevents traffic reaching unhealthy instances |
| P1 | Retries, idempotency and dead-letter handling for jobs | Makes batch processing resilient |
| P1 | Add a scheduler for recurring reports | Scheduling is configured but not running |
| P1 | Define upload-to-customer merge policy | Bulk outputs are not automatically merged |
| P2 | Model drift, data-quality and outcome monitoring | Detects production degradation |
| P2 | Model approval and registry workflow | Strengthens reproducibility |
| P2 | Consider secure HttpOnly auth cookies after threat modeling | Reduces token exposure to XSS |

## 10. Repository map

```text
telecom-upsell-intelligence/
├── frontend/                 React browser application
│   └── src/{pages,components,context,services}
├── backend/app/
│   ├── api/routes/           REST endpoints
│   ├── auth/                 JWT, passwords and permissions
│   ├── services/             Customer and outreach workflows
│   ├── ml/                   Live inference and decision engines
│   ├── models/               SQLAlchemy entities
│   ├── schemas/              API contracts
│   ├── database/             Connections and schema operations
│   └── tasks.py              Celery batch worker
├── ml/                       Offline training and shared preprocessing
├── data/sample/              Sample dataset
└── docs/                     Architecture, API and ML documentation
```

## 11. Presentation-ready summary

> The platform is a secure React and FastAPI application backed by MySQL, with
> explainable ML for customer prioritization and a Redis/Celery worker for large
> batch jobs. Its modular design stays simple today while allowing each heavy
> component to scale independently.
