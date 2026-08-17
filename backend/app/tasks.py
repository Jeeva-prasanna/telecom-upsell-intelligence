"""Celery tasks for CPU-intensive bulk LightGBM/SHAP scoring."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from celery import Celery
from sqlalchemy import func

from app.config import BACKEND_DIR, settings
from app.database.database import SessionLocal
from app.ml.predictor import get_predictor
from app.models.entities import Customer, DataQualityReport, DataUpload, PredictionOutput
from ml.preprocessing.validation import clean_dataset, profile_dataset

logger = logging.getLogger(__name__)
RESULT_DIR = BACKEND_DIR / "storage" / "results"

celery_app = Celery("telecom_upsell", broker=settings.REDIS_URL, backend=settings.REDIS_URL)
celery_app.conf.update(task_track_started=True, task_serializer="json", result_serializer="json",
                       accept_content=["json"], timezone="UTC", worker_prefetch_multiplier=1,
                       task_acks_late=True)


@celery_app.task(bind=True, name="telecom.process_bulk_upload")
def process_bulk_upload(self, upload_id: int, path_text: str) -> dict:
    """Persist status/results; never perform model or SHAP work in an API process."""
    db = SessionLocal()
    try:
        upload = db.get(DataUpload, upload_id)
        if upload is None:
            raise ValueError(f"Unknown upload {upload_id}")
        upload.status = "processing"
        db.commit()

        path = Path(path_text)
        raw = pd.read_csv(path) if path.suffix == ".csv" else pd.read_excel(path, engine="openpyxl")
        quality = profile_dataset(raw)
        if not quality["schema_ok"]:
            raise ValueError(f"Missing required columns: {', '.join(quality['missing_columns'])}")
        clean, clean_summary = clean_dataset(raw)
        predictor = get_predictor()
        if not predictor.ready:
            raise RuntimeError(predictor.load_error or "Model is not loaded")
        frame = predictor.prepare(clean)
        if "customer_id" not in frame.columns or frame["customer_id"].isna().all():
            count = db.query(func.count(Customer.id)).scalar() or 0
            frame["customer_id"] = [f"CUST{count + i + 1:05d}" for i in range(len(frame))]
        results = predictor.predict_frame(frame, with_explanations=True, top_n=3)
        rows = [{"customer_id": r["customer_id"], "prediction": r["prediction"],
                 "upsell_probability": r["probability"], "confidence": r["confidence"],
                 "opportunity_score": r["opportunity_score"], "priority": r["priority"],
                 "retention_status": r["retention_status"], "recommended_offer": r["recommended_offer"]}
                for r in results]
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
        result_file = f"predictions_{upload_id}.csv"
        pd.DataFrame(rows).to_csv(RESULT_DIR / result_file, index=False)
        known = {c.customer_id: c.id for c in db.query(Customer).filter(Customer.customer_id.in_([r["customer_id"] for r in results])).all()}
        db.add_all([PredictionOutput(upload_id=upload_id, customer_db_id=known.get(r["customer_id"]),
                    customer_id=r["customer_id"], prediction_label=r["prediction"],
                    upsell_probability=r["probability"], opportunity_score=r["opportunity_score"],
                    priority=r["priority"], shap_explanation=r["top_factors"],
                    score_components=r["score_components"],
                    retention_context={"status": r["retention_status"], "reasons": r["retention_reasons"]},
                    recommendation={"offer": r["recommended_offer"], "action": r["recommended_action"], "reason": r["recommendation_reason"]})
                    for r in results])
        up = sum(r["prediction"] == "Upsell" for r in rows)
        high, medium = sum(r["priority"] == "High" for r in rows), sum(r["priority"] == "Medium" for r in rows)
        summary = {"rows_uploaded": quality["total_records"], "valid_rows": quality["valid_records"],
                   "invalid_rows": quality["total_records"] - quality["valid_records"],
                   "duplicates": clean_summary["duplicates_removed"], "predicted_upsell": up,
                   "predicted_non_upsell": len(rows) - up, "high_opportunities": high,
                   "medium_opportunities": medium, "quality_score": quality["quality_score"]}
        upload.rows_uploaded, upload.valid_rows, upload.invalid_rows = quality["total_records"], quality["valid_records"], summary["invalid_rows"]
        upload.duplicates, upload.predicted_upsell, upload.predicted_non_upsell = clean_summary["duplicates_removed"], up, len(rows) - up
        upload.high_opportunities, upload.medium_opportunities = high, medium
        upload.status, upload.result_file = "completed", result_file
        upload.result_summary, upload.result_preview, upload.completed_at = summary, rows[:25], datetime.now(timezone.utc)
        db.add(DataQualityReport(upload_id=upload_id, source=path.name, total_records=quality["total_records"],
            valid_records=quality["valid_records"], duplicate_records=quality["duplicate_rows"],
            missing_values=quality["missing_values"], invalid_values=quality["invalid_values"],
            quality_score=quality["quality_score"], details=quality))
        db.commit()
        return {"upload_id": upload_id, "status": "completed"}
    except Exception as exc:
        db.rollback()
        upload = db.get(DataUpload, upload_id)
        if upload:
            upload.status, upload.failure_reason, upload.completed_at = "failed", str(exc)[:4000], datetime.now(timezone.utc)
            db.commit()
        logger.exception("Bulk upload %s failed", upload_id)
        raise
    finally:
        db.close()
