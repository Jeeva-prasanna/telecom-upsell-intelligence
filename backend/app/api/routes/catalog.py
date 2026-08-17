"""/api/segments and /api/recommendations - reference data for the UI."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.deps import require_permissions
from app.database.session import get_db
from app.models.entities import Customer, CustomerPrediction, Recommendation, User

router = APIRouter(tags=["catalog"])


@router.get("/segments")
def segments(db: Session = Depends(get_db),
             _: User = Depends(require_permissions("customers:view"))):
    rows = (db.query(Customer.segment, func.count(Customer.id),
                     func.avg(Customer.total_charge),
                     func.avg(CustomerPrediction.opportunity_score),
                     func.sum(CustomerPrediction.upsell_probability))
            .outerjoin(CustomerPrediction,
                       (CustomerPrediction.customer_id == Customer.customer_id)
                       & CustomerPrediction.is_current.is_(True))
            .group_by(Customer.segment)
            .order_by(func.count(Customer.id).desc()).all())

    descriptions = {
        "Premium Subscribers": "Heavy users who already pay for at least one add-on.",
        "High-Value Customers": "Usage above the premium threshold with no add-on yet.",
        "International Users": "More than 2% of their calling is international.",
        "Long-Tenure Customers": "150+ months on the network.",
        "High Usage / Low Plan": "600+ minutes on a base plan - clear upgrade headroom.",
        "Retention Risk": "Four or more service calls. Fix the relationship first.",
        "Standard Customers": "No distinguishing high-value signal today.",
    }
    return {"segments": [
        {"segment": s or "Unclassified", "count": int(n),
         "avg_charge": round(float(c or 0), 2),
         "avg_opportunity": round(float(o or 0), 1),
         "description": descriptions.get(s, "")}
        for s, n, c, o, _p in rows]}


@router.get("/recommendations")
def recommendations(db: Session = Depends(get_db),
                    _: User = Depends(require_permissions("customers:view"))):
    """Offer catalogue joined to how many customers currently map to each offer."""
    counts = dict(db.query(CustomerPrediction.recommended_offer, func.count())
                  .filter(CustomerPrediction.is_current.is_(True))
                  .group_by(CustomerPrediction.recommended_offer).all())
    offers = db.query(Recommendation).filter(Recommendation.is_active.is_(True)).all()
    return {"offers": [
        {"code": o.code, "name": o.name, "category": o.category,
         "description": o.description, "monthly_price": o.monthly_price,
         "customer_count": int(counts.get(o.name, 0))}
        for o in offers]}
