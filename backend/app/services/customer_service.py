"""Customer queries backing the Explorer, Queue and High-Potential pages."""

from __future__ import annotations

import math

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.entities import ContactState, Customer, CustomerPrediction

SORTABLE = {
    "opportunity_score": CustomerPrediction.opportunity_score,
    "upsell_probability": CustomerPrediction.upsell_probability,
    "total_charge": Customer.total_charge,
    "total_mins": Customer.total_mins,
    "account_length": Customer.account_length,
    "customer_id": Customer.customer_id,
}


def base_query(db: Session):
    """Customers joined to their CURRENT prediction and contact state."""
    return (
        db.query(Customer, CustomerPrediction, ContactState)
        .outerjoin(CustomerPrediction,
                   (CustomerPrediction.customer_id == Customer.customer_id)
                   & (CustomerPrediction.is_current.is_(True)))
        .outerjoin(ContactState, ContactState.customer_id == Customer.customer_id)
    )


def apply_filters(query, *, search: str | None = None, priority: str | None = None,
                  segment: str | None = None, outreach_status: str | None = None,
                  retention: str | None = None, offer: str | None = None,
                  min_probability: float | None = None,
                  assigned_to: int | None = None,
                  uncontacted_only: bool = False):
    if search:
        term = f"%{search.strip()}%"
        query = query.filter(or_(Customer.customer_id.ilike(term),
                                 Customer.phone_masked.ilike(term),
                                 Customer.segment.ilike(term)))
    if priority and priority.lower() != "all":
        query = query.filter(CustomerPrediction.priority == priority.title())
    if segment and segment.lower() != "all":
        query = query.filter(Customer.segment == segment)
    if retention and retention.lower() != "all":
        query = query.filter(CustomerPrediction.retention_status == retention)
    if offer and offer.lower() != "all":
        query = query.filter(CustomerPrediction.recommended_offer == offer)
    if min_probability is not None:
        query = query.filter(CustomerPrediction.upsell_probability >= min_probability)
    if assigned_to is not None:
        query = query.filter(Customer.assigned_to == assigned_to)
    if outreach_status and outreach_status.lower() != "all":
        normalized_status = outreach_status.upper()
        if normalized_status in {"NEW", "PENDING"}:
            query = query.filter(or_(ContactState.outreach_status.is_(None),
                                     ContactState.outreach_status.in_(["New", "PENDING"])))
        else:
            # Legacy title-case states remain readable while all newly written
            # operational states use the canonical uppercase values.
            query = query.filter(func.upper(ContactState.outreach_status) == normalized_status)
    if uncontacted_only:
        query = query.filter(or_(ContactState.last_contact_date.is_(None),
                                 ContactState.contact_count == 0))
    return query


def serialise(customer: Customer, prediction: CustomerPrediction | None,
              state: ContactState | None) -> dict:
    top_reason = ""
    if prediction and prediction.top_factors:
        positives = [f for f in prediction.top_factors if f.get("impact") == "positive"]
        chosen = positives[0] if positives else prediction.top_factors[0]
        top_reason = chosen.get("explanation", "")
    return {
        "customer_id": customer.customer_id,
        "phone_masked": customer.phone_masked,
        "segment": customer.segment,
        "account_length": customer.account_length,
        "total_mins": round(customer.total_mins, 1),
        "total_charge": round(customer.total_charge, 2),
        "custserv_calls": customer.custserv_calls,
        "upsell_probability": round(prediction.upsell_probability, 4) if prediction else 0.0,
        "probability_is_calibrated": bool(prediction.probability_is_calibrated) if prediction else False,
        "opportunity_score": round(prediction.opportunity_score, 1) if prediction else 0.0,
        "priority": prediction.priority if prediction else "Low",
        "prediction_label": prediction.prediction_label if prediction else "Not scored",
        "top_reason": top_reason,
        "recommended_action": prediction.recommended_action if prediction else "",
        "recommended_offer": prediction.recommended_offer if prediction else "",
        "retention_status": prediction.retention_status if prediction else "Low Risk",
        "outreach_status": (state.outreach_status if state and state.outreach_status
                            else "PENDING"),
        "last_contact": state.last_contact_date if state else None,
        "contact_count": state.contact_count if state else 0,
        "assigned_to": customer.assigned_to,
    }


def paginate(query, page: int, page_size: int, sort_by: str = "opportunity_score",
             sort_dir: str = "desc") -> dict:
    total = query.order_by(None).count()
    column = SORTABLE.get(sort_by, CustomerPrediction.opportunity_score)
    query = query.order_by(column.desc() if sort_dir == "desc" else column.asc())
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": [serialise(c, p, s) for c, p, s in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(math.ceil(total / page_size), 1) if page_size else 1,
    }


def priority_counts(db: Session) -> dict[str, int]:
    rows = (db.query(CustomerPrediction.priority, func.count())
            .filter(CustomerPrediction.is_current.is_(True))
            .group_by(CustomerPrediction.priority).all())
    return {p: int(n) for p, n in rows}
