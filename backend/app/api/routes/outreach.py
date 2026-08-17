"""/api/outreach - the employee action workflow (spec sections 9, 10, 27)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import case, func
from sqlalchemy.orm import Session

from app.auth.deps import require_permissions, write_audit
from app.database.session import get_db
from app.models.entities import (
    ContactState, Customer, CustomerPrediction, FollowUp,
    OutreachRecord, User,
)
from app.schemas.schemas import MessageResponse, OutreachCreate
from app.services.contact_service import (
    STATUS_BY_OUTCOME, contact_status, get_state, register_contact,
)

router = APIRouter(prefix="/outreach", tags=["outreach"])


def _outcome_feature_snapshot(customer: Customer) -> dict:
    """Feature values known when an employee records an outcome.

    This immutable snapshot prevents a later bulk upload from rewriting the
    training inputs associated with an Accepted or Rejected decision.
    """
    return {
        name: getattr(customer, name)
        for name in (
            "account_length", "area_code", "international_plan", "voice_mail_plan",
            "vmail_message", "day_mins", "day_calls", "day_charge", "eve_mins",
            "eve_calls", "eve_charge", "night_mins", "night_calls", "night_charge",
            "intl_mins", "intl_calls", "intl_charge", "custserv_calls", "total_mins",
            "total_calls", "total_charge", "avg_mins_per_call", "intl_usage_ratio",
            "service_call_ratio",
        )
    }


@router.post("", response_model=MessageResponse)
def record_outreach(payload: OutreachCreate, request: Request,
                    db: Session = Depends(get_db),
                    user: User = Depends(require_permissions("outreach:record"))):
    """Record the result of a contact attempt and advance the fatigue counters."""
    customer = db.query(Customer).filter(
        Customer.customer_id == payload.customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")

    if user.role_name == "employee" and customer.assigned_to not in (None, user.id):
        raise HTTPException(status_code=403,
                            detail="This customer is assigned to another employee.")

    # Fatigue protection: block unless the caller explicitly overrides, and only
    # managers/admins may override.
    state = get_state(db, payload.customer_id)
    status_info = contact_status(state)
    if not status_info["can_contact"] and not payload.override_cooldown:
        raise HTTPException(status_code=409, detail=status_info["message"])
    if not status_info["can_contact"] and payload.override_cooldown \
            and user.role_name not in ("admin", "manager"):
        raise HTTPException(
            status_code=403,
            detail="Only a manager or administrator can override a contact cooldown.")

    now = datetime.now(timezone.utc)
    current_prediction = (db.query(CustomerPrediction)
                          .filter(CustomerPrediction.customer_id == customer.customer_id,
                                  CustomerPrediction.is_current.is_(True)).first())
    record = OutreachRecord(
        customer_id=payload.customer_id,
        employee_id=user.id,
        status=STATUS_BY_OUTCOME.get(payload.outcome, "CONTACTED"),
        outcome=payload.outcome,
        channel=payload.channel,
        offer_presented=payload.offer_presented,
        notes=payload.notes,
        feature_snapshot=_outcome_feature_snapshot(customer),
        prediction_snapshot={
            "model_version": current_prediction.model_version if current_prediction else "",
            "opportunity_score": current_prediction.opportunity_score if current_prediction else None,
            "priority": current_prediction.priority if current_prediction else "",
            "probability": current_prediction.upsell_probability if current_prediction else None,
            "probability_is_calibrated": bool(current_prediction.probability_is_calibrated)
            if current_prediction else False,
        },
        contacted_at=now,
    )
    db.add(record)
    register_contact(db, payload.customer_id, payload.outcome)

    if payload.followup_date:
        if payload.followup_date < date.today():
            raise HTTPException(status_code=422,
                                detail="Follow-up date cannot be in the past.")
        db.add(FollowUp(customer_id=payload.customer_id, employee_id=user.id,
                        due_date=payload.followup_date,
                        reason=f"Follow-up after '{payload.outcome}'"))

    write_audit(db, user, "record_outreach", "customer", payload.customer_id,
                {"outcome": payload.outcome, "channel": payload.channel,
                 "override": payload.override_cooldown},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return MessageResponse(message=f"Recorded '{payload.outcome}' for {payload.customer_id}.")


@router.get("/{customer_id}")
def outreach_for_customer(customer_id: str, db: Session = Depends(get_db),
                          _: User = Depends(require_permissions("outreach:view"))):
    records = (db.query(OutreachRecord, User)
               .outerjoin(User, User.id == OutreachRecord.employee_id)
               .filter(OutreachRecord.customer_id == customer_id)
               .order_by(OutreachRecord.created_at.desc()).all())
    state = db.query(ContactState).filter(
        ContactState.customer_id == customer_id).first()
    return {
        "contact": contact_status(state),
        "history": [
            {"id": r.id, "status": r.status, "outcome": r.outcome,
             "channel": r.channel, "offer_presented": r.offer_presented,
             "notes": r.notes, "employee": u.full_name if u else "System",
             "contacted_at": r.contacted_at, "created_at": r.created_at}
            for r, u in records
        ],
    }


@router.get("/followups/due")
def due_followups(days_ahead: int = Query(7, ge=0, le=90),
                  db: Session = Depends(get_db),
                  user: User = Depends(require_permissions("outreach:view"))):
    query = (db.query(FollowUp, Customer, CustomerPrediction)
             .join(Customer, Customer.customer_id == FollowUp.customer_id)
             .outerjoin(CustomerPrediction,
                        (CustomerPrediction.customer_id == FollowUp.customer_id)
                        & CustomerPrediction.is_current.is_(True))
             .filter(FollowUp.completed.is_(False)))
    if user.role_name == "employee":
        query = query.filter(FollowUp.employee_id == user.id)

    rows = query.order_by(FollowUp.due_date.asc()).limit(200).all()
    today = date.today()
    return {"followups": [
        {"id": f.id, "customer_id": f.customer_id, "due_date": f.due_date,
         "reason": f.reason, "overdue": f.due_date < today,
         "days_until": (f.due_date - today).days,
         "priority": p.priority if p else "Low",
         "opportunity_score": round(p.opportunity_score, 1) if p else 0.0,
         "recommended_offer": p.recommended_offer if p else ""}
        for f, c, p in rows
        if (f.due_date - today).days <= days_ahead
    ]}


@router.post("/followups/{followup_id}/complete", response_model=MessageResponse)
def complete_followup(followup_id: int, db: Session = Depends(get_db),
                      user: User = Depends(require_permissions("outreach:record"))):
    followup = db.query(FollowUp).filter(FollowUp.id == followup_id).first()
    if not followup:
        raise HTTPException(status_code=404, detail="Follow-up not found.")
    followup.completed = True
    write_audit(db, user, "complete_followup", "followup", str(followup_id),
                {"customer_id": followup.customer_id}, commit=False)
    db.commit()
    return MessageResponse(message="Follow-up marked complete.")


@router.get("/performance/team")
def team_performance(db: Session = Depends(get_db),
                     _: User = Depends(require_permissions("team:view"))):
    """Manager view of employee outreach performance (spec section 27)."""
    rows = (db.query(
        User.id, User.full_name, User.username,
        func.count(OutreachRecord.id),
        func.sum(case((OutreachRecord.outcome == "Interested", 1), else_=0)),
        func.sum(case((OutreachRecord.outcome == "Accepted", 1), else_=0)),
        func.sum(case((OutreachRecord.outcome == "Rejected", 1), else_=0)))
        .outerjoin(OutreachRecord, OutreachRecord.employee_id == User.id)
        .group_by(User.id, User.full_name, User.username).all())

    assigned = dict(db.query(Customer.assigned_to, func.count())
                    .filter(Customer.assigned_to.isnot(None))
                    .group_by(Customer.assigned_to).all())

    team = []
    for uid, full_name, username, contacted, interested, accepted, rejected in rows:
        contacted = int(contacted or 0)
        if not contacted and not assigned.get(uid):
            continue
        accepted = int(accepted or 0)
        team.append({
            "employee_id": uid,
            "employee": full_name or username,
            "customers_assigned": int(assigned.get(uid, 0)),
            "customers_contacted": contacted,
            "interested": int(interested or 0),
            "accepted": accepted,
            "rejected": int(rejected or 0),
            "conversion_rate": round(100.0 * accepted / contacted, 1) if contacted else 0.0,
        })
    team.sort(key=lambda r: (-r["conversion_rate"], -r["accepted"]))
    return {"team": team}
