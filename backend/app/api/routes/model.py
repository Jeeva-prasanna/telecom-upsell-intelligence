"""/api/model - status, metrics, versioning and explainability (sections 20-21)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.deps import require_permissions, write_audit
from app.database.session import get_db
from app.ml.predictor import get_predictor
from app.models.entities import ModelMetric, ModelVersion, User
from app.schemas.schemas import MessageResponse

router = APIRouter(prefix="/model", tags=["model"])


@router.get("/status")
def model_status(_: User = Depends(require_permissions("model:view"))):
    return get_predictor().status()


@router.get("/metrics")
def model_metrics(db: Session = Depends(get_db),
                  _: User = Depends(require_permissions("model:view"))):
    """
    Full evaluation bundle. Both targets are returned so the UI can show the
    honest picture: the upsell model reproduces a deterministic rule, while the
    retention model is scored on real outcomes.
    """
    predictor = get_predictor()
    if not predictor.ready:
        raise HTTPException(status_code=503,
                            detail=predictor.load_error or "Model is not loaded.")

    meta = predictor.metadata
    upsell = meta.get("metrics", {})
    churn = meta.get("churn_metrics") or {}
    active = db.query(ModelVersion).filter(ModelVersion.status == "active").first()

    return {
        "model": predictor.status(),
        "registered_version_id": active.id if active else None,
        "upsell": {
            "test": upsell.get("test", {}),
            "validation": upsell.get("validation", {}),
            "curves": upsell.get("curves", {}),
            "best_f1_threshold": upsell.get("best_f1_threshold"),
        },
        "retention": {
            "test": churn.get("test", {}),
            "validation": churn.get("validation", {}),
            "curves": churn.get("curves", {}),
            "best_f1_threshold": churn.get("best_f1_threshold"),
        },
        "ablation": meta.get("ablation", {}),
        "feature_importance": meta.get("feature_importance", [])[:20],
        "shap_summary": meta.get("shap_summary", [])[:20],
        "class_balance": meta.get("class_balance", {}),
        "label_definition": meta.get("label_definition", ""),
        "excluded_features": meta.get("features", {}).get("excluded_for_leakage", {}),
        "hyperparameters": meta.get("hyperparameters", {}),
        "honesty_note": meta.get("honesty_note", ""),
    }


@router.get("/explain")
def global_explanation(_: User = Depends(require_permissions("explain:view"))):
    """Global SHAP view - what drives the model overall, in business language."""
    predictor = get_predictor()
    if not predictor.ready:
        raise HTTPException(status_code=503, detail="Model is not loaded.")
    return {
        "shap_summary": predictor.metadata.get("shap_summary", [])[:15],
        "feature_importance": predictor.metadata.get("feature_importance", [])[:15],
        "note": ("Bars show how strongly each factor moves the model's decision "
                 "across all customers. Individual customers can differ - open a "
                 "customer to see their own drivers."),
    }


@router.get("/versions")
def list_versions(db: Session = Depends(get_db),
                  _: User = Depends(require_permissions("model:view"))):
    versions = (db.query(ModelVersion)
                .order_by(ModelVersion.created_at.desc()).all())
    out = []
    for v in versions:
        metrics = {m.target: {
            "accuracy": m.accuracy, "precision": m.precision, "recall": m.recall,
            "f1": m.f1, "roc_auc": m.roc_auc, "pr_auc": m.pr_auc,
            "pr_auc_baseline": m.pr_auc_baseline,
            "confusion_matrix": m.confusion_matrix,
        } for m in v.metrics if m.split == "test"}
        out.append({
            "id": v.id, "model_id": v.model_id, "version": v.version,
            "algorithm": v.algorithm, "training_date": v.training_date,
            "dataset_version": v.dataset_version, "training_rows": v.training_rows,
            "validation_rows": v.validation_rows, "test_rows": v.test_rows,
            "feature_count": v.feature_count, "status": v.status,
            "created_by": v.created_by, "notes": v.notes, "metrics": metrics,
        })
    return {"versions": out}


@router.post("/versions/{version_id}/activate", response_model=MessageResponse)
def activate_version(version_id: int, db: Session = Depends(get_db),
                     user: User = Depends(require_permissions("model:manage"))):
    """Exactly one model may be active for production scoring (spec section 21)."""
    version = db.query(ModelVersion).filter(ModelVersion.id == version_id).first()
    if not version:
        raise HTTPException(status_code=404, detail="Model version not found.")

    db.query(ModelVersion).filter(ModelVersion.model_id == version.model_id).update(
        {ModelVersion.status: "archived"}, synchronize_session=False)
    version.status = "active"
    write_audit(db, user, "activate_model", "model_version", str(version_id),
                {"version": version.version}, commit=False)
    db.commit()
    return MessageResponse(
        message=f"{version.model_id} {version.version} is now the active model.")


@router.post("/reload", response_model=MessageResponse)
def reload_model(db: Session = Depends(get_db),
                 user: User = Depends(require_permissions("model:manage"))):
    """Pick up newly-trained artifacts without restarting the service."""
    predictor = get_predictor()
    predictor.reload()
    write_audit(db, user, "reload_model", "model", predictor.model_version,
                {"ready": predictor.ready})
    if not predictor.ready:
        raise HTTPException(status_code=503, detail=predictor.load_error)
    return MessageResponse(message=f"Model v{predictor.model_version} reloaded.")


@router.get("/metrics/{version_id}")
def version_metrics(version_id: int, db: Session = Depends(get_db),
                    _: User = Depends(require_permissions("model:view"))):
    metrics = db.query(ModelMetric).filter(
        ModelMetric.model_version_id == version_id).all()
    if not metrics:
        raise HTTPException(status_code=404, detail="No metrics for that version.")
    return {"metrics": [
        {"split": m.split, "target": m.target, "accuracy": m.accuracy,
         "precision": m.precision, "recall": m.recall, "f1": m.f1,
         "roc_auc": m.roc_auc, "pr_auc": m.pr_auc,
         "pr_auc_baseline": m.pr_auc_baseline,
         "confusion_matrix": m.confusion_matrix, "curves": m.curves}
        for m in metrics]}
