"""
Seed the database from the cleaned dataset and the trained model.

    python -m app.database.seed              # from backend/
    python -m app.database.seed --reset      # drop and rebuild

Scores every customer in one batch (never one request at a time), then creates
realistic outreach history so the queue, fatigue rules and manager analytics
have something to show on first boot.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
for p in (str(BACKEND_DIR), str(PROJECT_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.auth.security import hash_password  # noqa: E402
from app.database.session import (  # noqa: E402
    Base, SessionLocal, analyze, engine, init_db,
)
from app.ml.predictor import get_predictor  # noqa: E402
from app.services.phone_identity import mask_phone, normalize_phone, phone_lookup_hash  # noqa: E402
from app.models.entities import (  # noqa: E402
    AuditLog, BusinessRule, ContactState, Customer, CustomerPrediction,
    DataQualityReport, FollowUp, ModelMetric, ModelVersion,
    OutreachRecord, Recommendation, Report, Role, User,
)
from ml.config import OFFERS, default_business_rules  # noqa: E402
from ml.preprocessing.validation import clean_dataset, profile_dataset  # noqa: E402

DATA_FILE = PROJECT_ROOT / "data" / "sample" / "final_cleaned_dataset.csv"
random.seed(42)

ROLES = [
    ("admin", "Full platform access, user and model management."),
    ("analyst", "Dashboards, predictions, explanations, uploads and outreach."),
    ("employee", "Assigned customers, predictions, outreach and follow-ups."),
    ("manager", "Team performance, analytics and reporting."),
]

# Demo accounts. Passwords are hashed; change them before any real deployment.
USERS = [
    ("admin", "admin@telecom.local", "System Administrator", "admin", "Admin@123"),
    ("analyst", "analyst@telecom.local", "Priya Sharma", "analyst", "Analyst@123"),
    ("manager", "manager@telecom.local", "Rahul Verma", "manager", "Manager@123"),
    ("employee", "employee@telecom.local", "Anita Desai", "employee", "Employee@123"),
    ("employee2", "employee2@telecom.local", "Vikram Rao", "employee", "Employee@123"),
]

OUTCOMES = ["Interested", "Accepted", "Rejected", "Not Reachable",
            "Call Back Later", "Already Has Similar Plan", "Retention Required"]
OUTCOME_WEIGHTS = [0.22, 0.14, 0.24, 0.14, 0.14, 0.07, 0.05]


def log(msg: str) -> None:
    print(f"[seed] {msg}", flush=True)


def reset_database() -> None:
    log("dropping all tables")
    Base.metadata.drop_all(bind=engine)


def seed() -> None:
    init_db()
    predictor = get_predictor()
    if not predictor.ready:
        raise SystemExit(
            f"Model artifacts unavailable: {predictor.load_error}\n"
            f"Run `python -m ml.training.train` from the project root first.")

    with SessionLocal() as db:
        # ------------------------------------------------------------ roles
        if not db.query(Role).count():
            for name, description in ROLES:
                db.add(Role(name=name, description=description))
            db.commit()
            log(f"created {len(ROLES)} roles")

        roles = {r.name: r for r in db.query(Role).all()}

        # ------------------------------------------------------------ users
        if not db.query(User).count():
            manager = None
            for username, email, full_name, role, password in USERS:
                user = User(username=username, email=email, full_name=full_name,
                            hashed_password=hash_password(password),
                            role_id=roles[role].id, is_active=True)
                db.add(user)
                db.flush()
                if role == "manager":
                    manager = user
                elif role == "employee" and manager:
                    user.manager_id = manager.id
            db.commit()
            log(f"created {len(USERS)} users")

        users = {u.username: u for u in db.query(User).all()}
        employees = [users["employee"], users["employee2"], users["analyst"]]

        # -------------------------------------------------- business rules
        if not db.query(BusinessRule).count():
            descriptions = {
                "opportunity_weights": "Weights of the Customer Opportunity Score. Must sum to 1.0.",
                "priority_thresholds": "Opportunity score cut-offs for High / Medium priority.",
                "confidence_thresholds": "Certainty bands for the confidence label.",
                "retention_penalty": "Points deducted from opportunity when retention risk is raised.",
                "retention_rules": "Thresholds that trigger a retention flag.",
                "contact_fatigue": "Cooldown windows and the per-quarter contact cap.",
                "upsell_rule": "The documented Upsell Score formula.",
                "value_reference": "Population reference points used to normalise sub-scores.",
            }
            for key, value in default_business_rules().items():
                db.add(BusinessRule(key=key, value=value,
                                    description=descriptions.get(key, "")))
            db.commit()
            log("seeded business rules")

        # -------------------------------------------------- offer catalogue
        if not db.query(Recommendation).count():
            for code, offer in OFFERS.items():
                db.add(Recommendation(
                    code=code, name=offer["name"], category=offer["category"],
                    description=offer["description"],
                    monthly_price=offer["monthly_price"], is_active=True))
            db.commit()
            log(f"seeded {len(OFFERS)} offers")

        # -------------------------------------------------- model registry
        if not db.query(ModelVersion).count():
            meta = predictor.metadata
            ds = meta.get("dataset", {})
            version = ModelVersion(
                model_id=meta.get("model_id", "upsell-lgbm"),
                version=meta.get("version", "1.0.0"),
                algorithm=meta.get("algorithm", "LightGBM"),
                training_date=datetime.fromisoformat(
                    str(meta.get("training_date")).replace("Z", "+00:00"))
                if meta.get("training_date") else datetime.now(timezone.utc),
                dataset_version=ds.get("source_file", "final_cleaned_dataset.csv"),
                training_rows=ds.get("train_rows", 0),
                validation_rows=ds.get("validation_rows", 0),
                test_rows=ds.get("test_rows", 0),
                feature_count=meta.get("features", {}).get("count", 0),
                status="active", created_by="training-pipeline",
                notes=meta.get("honesty_note", ""))
            db.add(version)
            db.flush()

            for target, block in (("upsell", meta.get("metrics") or {}),
                                  ("retention", meta.get("churn_metrics") or {})):
                for split in ("validation", "test"):
                    m = block.get(split)
                    if not m:
                        continue
                    db.add(ModelMetric(
                        model_version_id=version.id, split=split, target=target,
                        accuracy=m.get("accuracy", 0), precision=m.get("precision", 0),
                        recall=m.get("recall", 0), f1=m.get("f1", 0),
                        roc_auc=m.get("roc_auc") or 0, pr_auc=m.get("pr_auc") or 0,
                        pr_auc_baseline=m.get("pr_auc_baseline", 0),
                        confusion_matrix=m.get("confusion_matrix", {}),
                        curves=block.get("curves", {}) if split == "test" else {},
                        extra={"n_samples": m.get("n_samples"),
                               "positive_rate": m.get("positive_rate")}))
            db.commit()
            log("registered model version + metrics")

        # ------------------------------------------------------- customers
        if db.query(Customer).count():
            log("customers already present - skipping import")
        else:
            if not DATA_FILE.exists():
                raise SystemExit(f"Dataset not found at {DATA_FILE}")

            log(f"loading {DATA_FILE.name}")
            raw = pd.read_csv(DATA_FILE)
            # Phone number is the operational identity. The source contains
            # repeated numbers, so retain the first customer for each number.
            raw["_phone_key"] = raw["Phone Number"].map(normalize_phone)
            raw = raw.drop_duplicates(subset=["_phone_key"], keep="first").drop(columns=["_phone_key"])
            quality = profile_dataset(raw)
            clean, clean_summary = clean_dataset(raw)

            frame = predictor.prepare(clean)
            frame["customer_id"] = [f"CUST{i + 1:05d}" for i in range(len(frame))]
            frame["segment"] = [predictor.assign_segment(r)
                                for r in frame.to_dict(orient="records")]

            log(f"scoring {len(frame)} customers (batch)")
            results = predictor.predict_frame(frame, with_explanations=True, top_n=6)

            customers, predictions = [], []
            # Assign every priority band independently. This prevents the old
            # i % 3 condition from putting all initially assigned work on one
            # employee and preserves an equal High/Medium/Low mix.
            priority_rotation = {"High": 0, "Medium": 0, "Low": 0}
            for i, result in enumerate(results):
                row = frame.iloc[i]
                phone = str(row.get("phone_number", "") or "")
                priority = result["priority"]
                assigned_employee = employees[
                    priority_rotation[priority] % len(employees)]
                priority_rotation[priority] += 1
                customers.append(Customer(
                    customer_id=result["customer_id"],
                    phone_number=normalize_phone(phone),
                    phone_masked=mask_phone(phone),
                    phone_lookup_hash=phone_lookup_hash(phone),
                    account_length=int(row["account_length"]),
                    area_code=int(row["area_code"]),
                    international_plan=int(row["international_plan"]),
                    voice_mail_plan=int(row["voice_mail_plan"]),
                    vmail_message=int(row["vmail_message"]),
                    day_mins=float(row["day_mins"]), day_calls=int(row["day_calls"]),
                    day_charge=float(row["day_charge"]),
                    eve_mins=float(row["eve_mins"]), eve_calls=int(row["eve_calls"]),
                    eve_charge=float(row["eve_charge"]),
                    night_mins=float(row["night_mins"]),
                    night_calls=int(row["night_calls"]),
                    night_charge=float(row["night_charge"]),
                    intl_mins=float(row["intl_mins"]), intl_calls=int(row["intl_calls"]),
                    intl_charge=float(row["intl_charge"]),
                    custserv_calls=int(row["custserv_calls"]),
                    total_mins=float(row["total_mins"]),
                    total_calls=int(row["total_calls"]),
                    total_charge=float(row["total_charge"]),
                    avg_mins_per_call=float(row["avg_mins_per_call"]),
                    intl_usage_ratio=float(row["intl_usage_ratio"]),
                    service_call_ratio=float(row["service_call_ratio"]),
                    churn=int(row.get("churn", 0) or 0),
                    segment=row["segment"],
                    assigned_to=assigned_employee.id,
                ))
                components = dict(result.get("score_components") or {})
                components["offer_code"] = result.get("offer_code", "")
                predictions.append(CustomerPrediction(
                    customer_id=result["customer_id"],
                    model_version=result["model_version"],
                    upsell_probability=result["probability"],
                    prediction_label=result["prediction"],
                    confidence=result["confidence"],
                    rule_upsell_score=result["rule_upsell_score"],
                    rule_upsell_category=result["rule_upsell_category"],
                    opportunity_score=result["opportunity_score"],
                    priority=result["priority"], score_components=components,
                    churn_probability=result.get("churn_probability") or 0.0,
                    retention_status=result["retention_status"],
                    retention_reasons=result.get("retention_reasons") or [],
                    top_factors=result.get("top_factors") or [],
                    recommended_offer=result.get("recommended_offer", ""),
                    recommended_action=result.get("recommended_action", ""),
                    recommendation_reason=result.get("recommendation_reason", ""),
                    is_current=True, source="batch"))

            db.bulk_save_objects(customers)
            db.commit()
            db.bulk_save_objects(predictions)
            db.commit()
            log(f"inserted {len(customers)} customers + predictions")

            db.add(DataQualityReport(
                source=DATA_FILE.name, total_records=quality["total_records"],
                valid_records=quality["valid_records"],
                duplicate_records=quality["duplicate_rows"],
                missing_values=quality["missing_values"],
                invalid_values=quality["invalid_values"],
                quality_score=quality["quality_score"], details=quality))
            db.commit()
            log(f"data quality score: {quality['quality_score']} "
                f"(dupes removed: {clean_summary['duplicates_removed']})")

        # -------------------------------------------- outreach demo history
        if not db.query(OutreachRecord).count():
            top = (db.query(CustomerPrediction)
                   .filter(CustomerPrediction.is_current.is_(True))
                   .order_by(CustomerPrediction.opportunity_score.desc())
                   .limit(320).all())
            now = datetime.now(timezone.utc)
            records, states, followups = [], [], []

            for i, prediction in enumerate(top):
                if i % 5 == 0:      # leave a fifth uncontacted so alerts are real
                    continue
                outcome = random.choices(OUTCOMES, weights=OUTCOME_WEIGHTS, k=1)[0]
                days_ago = random.randint(1, 45)
                contacted_at = now - timedelta(days=days_ago)
                employee = employees[i % len(employees)]
                from app.services.contact_service import (
                    COOLDOWN_BY_OUTCOME, STATUS_BY_OUTCOME,
                )
                records.append(OutreachRecord(
                    customer_id=prediction.customer_id, employee_id=employee.id,
                    status=STATUS_BY_OUTCOME.get(outcome, "Contacted"),
                    outcome=outcome, channel=random.choice(["Call", "SMS", "Email"]),
                    offer_presented=prediction.recommended_offer,
                    notes=f"Presented {prediction.recommended_offer}. Outcome: {outcome}.",
                    contacted_at=contacted_at, created_at=contacted_at))
                cooldown = COOLDOWN_BY_OUTCOME.get(outcome, 7)
                states.append(ContactState(
                    customer_id=prediction.customer_id,
                    last_contact_date=contacted_at,
                    contact_count=random.randint(1, 3),
                    last_contact_result=outcome,
                    next_allowed_contact_date=contacted_at + timedelta(days=cooldown),
                    outreach_status=STATUS_BY_OUTCOME.get(outcome, "Contacted")))
                if outcome in ("Call Back Later", "Interested"):
                    followups.append(FollowUp(
                        customer_id=prediction.customer_id, employee_id=employee.id,
                        due_date=date.today() + timedelta(days=random.randint(-6, 12)),
                        reason=f"Follow-up after '{outcome}'", completed=False))

            db.bulk_save_objects(records)
            db.bulk_save_objects(states)
            db.bulk_save_objects(followups)
            db.commit()
            log(f"created {len(records)} outreach records, {len(followups)} follow-ups")

        # The active queue must be fair too: some seeded customers have a
        # completed outcome and are not work for the delivery team. Rebalance
        # only PENDING/no-contact customers separately for each priority band.
        pending_counts = {employee.id: {"High": 0, "Medium": 0, "Low": 0}
                          for employee in employees}
        rotation_offset = 0
        for priority in ("High", "Medium", "Low"):
            pending_customers = (db.query(Customer)
                                 .join(CustomerPrediction,
                                       (CustomerPrediction.customer_id == Customer.customer_id)
                                       & (CustomerPrediction.is_current.is_(True)))
                                 .outerjoin(ContactState,
                                            ContactState.customer_id == Customer.customer_id)
                                 .filter(CustomerPrediction.priority == priority,
                                         (ContactState.id.is_(None))
                                         | (ContactState.outreach_status == "PENDING"))
                                 .order_by(CustomerPrediction.opportunity_score.desc(), Customer.id.asc())
                                 .all())
            for index, customer in enumerate(pending_customers):
                employee = employees[(rotation_offset + index) % len(employees)]
                customer.assigned_to = employee.id
                pending_counts[employee.id][priority] += 1
            rotation_offset = (rotation_offset + len(pending_customers)) % len(employees)
        db.commit()
        log("fairly assigned pending workload: " + ", ".join(
            f"{employee.username}="
            f"{sum(pending_counts[employee.id].values())}"
            for employee in employees))

        db.add(AuditLog(username="system", action="seed_database",
                        entity_type="system", entity_id="init",
                        detail={"customers": db.query(Customer).count()}))
        db.commit()

    analyze()
    log("done")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true",
                    help="Drop every table before seeding.")
    args = ap.parse_args()
    if args.reset:
        reset_database()
    seed()
