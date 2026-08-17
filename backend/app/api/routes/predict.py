"""/api/predict - single, stored-customer, bulk and what-if scoring."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auth.deps import require_permissions, write_audit
from app.database.session import get_db
from app.ml.predictor import get_predictor
from app.models.entities import Customer, CustomerPrediction, User
from app.schemas.schemas import CustomerFeatures, PredictionResult, SimulationRequest

router = APIRouter(prefix="/predict", tags=["prediction"])


def _require_ready():
    predictor = get_predictor()
    if not predictor.ready:
        raise HTTPException(
            status_code=503,
            detail=(predictor.load_error or "Model artifacts are not available. "
                    "Run the training pipeline before using prediction."))
    return predictor


def _customer_to_record(customer: Customer) -> dict:
    return {
        "customer_id": customer.customer_id,
        "account_length": customer.account_length,
        "area_code": customer.area_code,
        "international_plan": customer.international_plan,
        "voice_mail_plan": customer.voice_mail_plan,
        "vmail_message": customer.vmail_message,
        "day_mins": customer.day_mins, "day_calls": customer.day_calls,
        "day_charge": customer.day_charge,
        "eve_mins": customer.eve_mins, "eve_calls": customer.eve_calls,
        "eve_charge": customer.eve_charge,
        "night_mins": customer.night_mins, "night_calls": customer.night_calls,
        "night_charge": customer.night_charge,
        "intl_mins": customer.intl_mins, "intl_calls": customer.intl_calls,
        "intl_charge": customer.intl_charge,
        "custserv_calls": customer.custserv_calls,
        "assigned_to": customer.assigned_to,
    }


@router.post("", response_model=PredictionResult)
def predict_single(payload: CustomerFeatures, request: Request,
                   db: Session = Depends(get_db),
                   user: User = Depends(require_permissions("predict:run"))):
    """Manual prediction form (spec section 16)."""
    predictor = _require_ready()
    record = payload.model_dump()
    try:
        result = predictor.predict_one(record)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Every prediction is auditable (spec section 37).
    write_audit(db, user, "predict", "customer", result["customer_id"],
                {"probability": result["probability"],
                 "priority": result["priority"],
                 "model_version": result["model_version"],
                 "source": "manual"},
                ip=request.client.host if request.client else "")
    return result


@router.get("/customer/{customer_id}", response_model=PredictionResult)
def predict_stored_customer(customer_id: str, refresh: bool = False,
                            db: Session = Depends(get_db),
                            user: User = Depends(require_permissions("predict:run"))):
    """
    Score a customer already in the database. Returns the stored current
    prediction unless `refresh=true` forces a re-score.
    """
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404,
                            detail=f"No customer found with ID '{customer_id}'.")

    if not refresh:
        stored = (db.query(CustomerPrediction)
                  .filter(CustomerPrediction.customer_id == customer_id,
                          CustomerPrediction.is_current.is_(True)).first())
        if stored and stored.top_factors:
            return {
                "customer_id": stored.customer_id,
                "prediction": stored.prediction_label,
                "probability": stored.upsell_probability,
                "confidence": stored.confidence,
                "rule_upsell_score": stored.rule_upsell_score,
                "rule_upsell_category": stored.rule_upsell_category,
                "opportunity_score": stored.opportunity_score,
                "priority": stored.priority,
                "score_components": stored.score_components or {},
                "top_factors": stored.top_factors or [],
                "retention_status": stored.retention_status,
                "retention_reasons": stored.retention_reasons or [],
                "churn_probability": stored.churn_probability,
                "offer_code": (stored.score_components or {}).get("offer_code", ""),
                "recommended_offer": stored.recommended_offer,
                "offer_category": "",
                "offer_description": "",
                "monthly_price": 0.0,
                "recommended_action": stored.recommended_action,
                "recommendation_reason": stored.recommendation_reason,
                "alternatives": [],
                "model_version": stored.model_version,
            }

    predictor = _require_ready()
    result = predictor.predict_one(_customer_to_record(customer))
    _persist(db, result, user.id, source="refresh")
    db.commit()
    return result


@router.post("/simulate")
def simulate(payload: SimulationRequest, db: Session = Depends(get_db),
             user: User = Depends(require_permissions("predict:run"))):
    """
    What-if analysis (spec section 11): change an input, see the score move.
    e.g. drop service complaints 3 -> 0 and watch retention risk fall.
    """
    predictor = _require_ready()

    if payload.customer_id:
        customer = db.query(Customer).filter(
            Customer.customer_id == payload.customer_id).first()
        if not customer:
            raise HTTPException(status_code=404, detail="Customer not found.")
        base = _customer_to_record(customer)
    elif payload.base:
        base = payload.base.model_dump()
    else:
        raise HTTPException(status_code=422,
                            detail="Provide either a customer_id or a base record.")

    if not payload.overrides:
        raise HTTPException(status_code=422,
                            detail="Provide at least one field to simulate.")
    return predictor.simulate(base, payload.overrides)


def _persist(db: Session, result: dict, user_id: int | None,
             source: str = "batch") -> CustomerPrediction:
    """Supersede the previous prediction and store the new one (audit trail)."""
    (db.query(CustomerPrediction)
     .filter(CustomerPrediction.customer_id == result["customer_id"],
             CustomerPrediction.is_current.is_(True))
     .update({CustomerPrediction.is_current: False}, synchronize_session=False))

    components = dict(result.get("score_components") or {})
    components["offer_code"] = result.get("offer_code", "")

    row = CustomerPrediction(
        customer_id=result["customer_id"],
        model_version=result["model_version"],
        upsell_probability=result["probability"],
        prediction_label=result["prediction"],
        confidence=result["confidence"],
        rule_upsell_score=result["rule_upsell_score"],
        rule_upsell_category=result["rule_upsell_category"],
        opportunity_score=result["opportunity_score"],
        priority=result["priority"],
        score_components=components,
        churn_probability=result.get("churn_probability") or 0.0,
        retention_status=result["retention_status"],
        retention_reasons=result.get("retention_reasons") or [],
        top_factors=result.get("top_factors") or [],
        recommended_offer=result.get("recommended_offer", ""),
        recommended_action=result.get("recommended_action", ""),
        recommendation_reason=result.get("recommendation_reason", ""),
        is_current=True,
        created_by=user_id,
        source=source,
    )
    db.add(row)
    return row
