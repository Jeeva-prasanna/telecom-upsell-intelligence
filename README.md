# Telecom Upsell Intelligence Platform

An internal analytics platform that takes a telecom employee from
**Predict → Explain → Prioritize → Act → Track → Improve**.

React (Vite) → FastAPI → LightGBM + SHAP → SQLAlchemy → MySQL / SQLite

Every dashboard number, prediction, explanation, recommendation and report is
computed from the database and the trained model. Nothing in the UI is
hardcoded.

---

## Quick start

Two terminals, about two minutes.

### 1. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
python -c "import secrets; print('JWT_SECRET_KEY=' + secrets.token_urlsafe(48))"   # paste into .env

cd ..
python -m ml.training.train        # trains both models (~30s), writes ml/models/
cd backend
python -m app.database.seed        # creates tables, loads 7,132 customers, scores them
python run.py                      # http://localhost:8000  ·  docs at /docs
```

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev                        # http://localhost:5173
```

The database defaults to SQLite, so **no database server is required to run
this**. See *Using MySQL* below to switch.

### Sign in

| Role | Username | Password |
|---|---|---|
| Administrator | `admin` | `Admin@123` |
| Data Analyst | `analyst` | `Analyst@123` |
| Manager | `manager` | `Manager@123` |
| Outreach Employee | `employee` | `Employee@123` |

Seeded for evaluation only. Change them before any real deployment.

---

## What each role sees

The sidebar is built from a list the **API** returns after login — the frontend
never decides what a role may access. Every endpoint independently enforces
permissions, so hiding a route in React is convenience, not security.

| Page | Admin | Analyst | Manager | Employee |
|---|:-:|:-:|:-:|:-:|
| Dashboard | ✓ | ✓ | ✓ | ✓ |
| Customer Prediction | ✓ | ✓ | | ✓ |
| High-Potential Customers | ✓ | ✓ | ✓ | ✓ |
| Outreach Queue | ✓ | ✓ | ✓ | ✓ |
| Customer Explorer | ✓ | ✓ | ✓ | ✓ |
| Bulk Upload | ✓ | ✓ | | |
| Data Quality | ✓ | ✓ | ✓ | |
| Model Performance | ✓ | ✓ | ✓ | |
| Reports | ✓ | ✓ | ✓ | |
| Settings (users, rules, audit) | ✓ | | | |

An Outreach Employee also only sees customers assigned to them.

---

## The employee workflow

```
Login → Dashboard → 921 high-priority opportunities
      → Outreach Queue (ranked 1..N)
      → Open a customer
      → Probability · Opportunity score · SHAP explanation
      → Recommended offer + why
      → Retention check ("should we even be selling to them?")
      → Contact fatigue check ("were they called last week?")
      → Record outcome → Schedule follow-up
      → Manager sees conversion → Generate report → PDF / Excel
```

---

## What makes this more than a prediction dashboard

**Model score and business priority are separate.** The model answers "is this
an upsell candidate?"; the opportunity score answers "who do I call first?" —
blending customer value, engagement, product fit and contact history. A
customer can be 90% likely and still Medium priority.

**Retention comes before revenue.** Customers with unresolved service
complaints or high churn risk are flagged *Retention First* and excluded from
the High-Potential list, because pushing an offer at an unhappy customer tends
to lose the account.

**Contact fatigue protection.** The system tracks last contact date, contact
count, last result and next allowed date, and blocks repeat outreach with a
409 — only a manager can override.

**Recommendations are explainable rules, not model guesses.** The classifier
never saw an offer catalogue, so a separate rule engine picks the offer and
returns the reason it fired.

**What-if analysis.** Drop a customer's service complaints from 3 to 0 and
watch the retention status, opportunity score and recommended action recompute
live.

**Honest metrics.** The upsell model scores 1.00 across the board — and the app
says plainly why that is a property of a rule-derived label, not evidence of
skill. A second model trained on real churn outcomes (PR-AUC 0.847 against a
0.229 baseline) is where genuine performance is reported. See
[`docs/ml.md`](docs/ml.md).

---

## Using MySQL

SQLite is the zero-setup default. To use MySQL:

```bash
mysql -u root -p < backend/app/database/schema_mysql.sql
```

Then in `backend/.env`:

```ini
DATABASE_URL=mysql+pymysql://telecom_app:YOUR_PASSWORD@localhost:3306/telecom_upsell?charset=utf8mb4
```

Re-run `python -m app.database.seed`. The same SQLAlchemy models drive both
engines; the only difference is the connection URL.

> Note: placeholder values containing `CHANGE_ME` are treated as *unset*, so a
> fresh checkout falls back to SQLite instead of failing to reach a MySQL
> server that was never configured.

---

## Project structure

```
telecom-upsell-intelligence/
├── frontend/            React + Vite + Tailwind + Recharts
│   └── src/{components,pages,layouts,hooks,services,context,utils}
├── backend/             FastAPI
│   └── app/{api,models,schemas,services,ml,auth,database,utils}
├── ml/                  Training pipeline (framework-independent)
│   ├── config.py        Single source of truth for every business rule
│   ├── preprocessing/   Feature engineering + validation (shared with backend)
│   ├── training/        train.py
│   ├── evaluation/      metrics.py
│   ├── explainability/  shap_explainer.py
│   └── models/          Saved artifacts
├── data/sample/         The cleaned dataset
└── docs/                architecture.md · api.md · ml.md
```

---

## Testing what you just built

```bash
curl http://localhost:8000/api/health
# {"status":"ok", "model_ready":true, "model_version":"1.0.0", ...}
```

Interactive API docs: <http://localhost:8000/docs>

---

## Notes on the stack

**Server.** The brief listed `waitress`. Waitress is a WSGI server and FastAPI
is an ASGI application, so it cannot serve this app. `run.py` uses uvicorn,
which is the ASGI equivalent the FastAPI project itself recommends. For
production:

```bash
gunicorn app.main:app -k uvicorn.workers.UvicornWorker -w 4 -b 0.0.0.0:8000
```

**Password hashing.** bcrypt is used directly rather than through passlib,
whose bcrypt backend breaks across bcrypt 4.x releases.

**Secrets.** Nothing sensitive is committed. `.env.example` carries
placeholders only; `.env` is gitignored. The frontend receives no credentials —
email provider keys are read server-side and only a boolean "configured" flag
is exposed.

---

## Known limitations

- Scheduled email delivery is wired to configuration and the UI but not to a
  running scheduler; add APScheduler or a system cron calling
  `POST /api/reports/generate`.
- Bulk upload scores and stores results for download but does not merge new
  customers into the `customers` table (deliberate — merge policy is a business
  decision, and the endpoint takes a `persist` flag ready for it).
- The retention model is trained on the historical `Churn` column; in
  production it would need periodic retraining as outcomes accumulate.

---

## Documentation

- [`docs/architecture.md`](docs/architecture.md) — layers, request flow, database schema
- [`docs/api.md`](docs/api.md) — every endpoint, with request/response examples
- [`docs/ml.md`](docs/ml.md) — models, metrics, leakage controls, data findings
