"""/api/customers - Explorer, High-Potential list and the detail page."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.deps import ADMIN, MANAGER, require_permissions, write_audit
from app.database.session import get_db
from app.models.entities import (
    ContactState, Customer, CustomerPrediction, FollowUp, OutreachRecord, User,
)
from app.schemas.schemas import (
    AssignRequest, BatchAssignmentRequest, FairAssignmentRequest, CustomerStatusUpdate, MessageResponse, PaginatedCustomers,
)
from app.services import customer_service as cs
from app.services.contact_service import contact_status

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get("", response_model=PaginatedCustomers)
def list_customers(
    search: str | None = None,
    priority: str | None = None,
    segment: str | None = None,
    outreach_status: str | None = None,
    status_filter: str | None = Query("pending", alias="status"),
    retention: str | None = None,
    offer: str | None = None,
    min_probability: float | None = Query(None, ge=0, le=1),
    uncontacted_only: bool = False,
    mine_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    sort_by: str = "opportunity_score",
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("customers:view")),
):
    query = cs.base_query(db)

    # An outreach employee only ever sees their own book of customers, unless
    # nothing has been assigned to them yet.
    assigned_filter = None
    if mine_only or user.role_name == "employee":
        has_assignments = db.query(func.count(Customer.id)).filter(
            Customer.assigned_to == user.id).scalar() or 0
        if has_assignments:
            assigned_filter = user.id

    query = cs.apply_filters(
        query, search=search, priority=priority, segment=segment,
        outreach_status=outreach_status if outreach_status is not None else status_filter,
        retention=retention, offer=offer,
        min_probability=min_probability, assigned_to=assigned_filter,
        uncontacted_only=uncontacted_only,
    )
    return cs.paginate(query, page, page_size, sort_by, sort_dir)


@router.get("/queue", response_model=PaginatedCustomers)
def contact_queue(
    priority: str | None = None,
    outreach_status: str | None = None,
    status_filter: str | None = Query("pending", alias="status"),
    retention: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(require_permissions("outreach:view")),
):
    """
    Contact Priority Queue (spec section 8) - ranked by opportunity score so an
    employee works top-down instead of searching thousands of records.
    """
    query = cs.base_query(db)
    assigned_filter = None
    if user.role_name == "employee":
        has_assignments = db.query(func.count(Customer.id)).filter(
            Customer.assigned_to == user.id).scalar() or 0
        assigned_filter = user.id if has_assignments else None

    query = cs.apply_filters(query, priority=priority,
                             outreach_status=outreach_status if outreach_status is not None else status_filter,
                             retention=retention, assigned_to=assigned_filter)
    result = cs.paginate(query, page, page_size, "opportunity_score", "desc")
    offset = (page - 1) * page_size
    for i, item in enumerate(result["items"]):
        item["rank"] = offset + i + 1
    return result


@router.get("/filters")
def filter_options(db: Session = Depends(get_db),
                   _: User = Depends(require_permissions("customers:view"))):
    """Populate dropdowns from real data instead of hardcoding them in React."""
    segments = [s for (s,) in db.query(Customer.segment).distinct().all() if s]
    offers = [o for (o,) in db.query(CustomerPrediction.recommended_offer)
              .filter(CustomerPrediction.is_current.is_(True)).distinct().all() if o]
    return {
        "segments": sorted(segments),
        "offers": sorted(offers),
        "priorities": ["High", "Medium", "Low"],
        "retention_statuses": ["Low Risk", "Medium Risk", "High Risk"],
        "outreach_statuses": ["PENDING", "CONTACTED", "INTERESTED", "REJECTED"],
    }


@router.get("/{customer_id}")
def customer_detail(customer_id: str, db: Session = Depends(get_db),
                    user: User = Depends(require_permissions("customers:view"))):
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404,
                            detail=f"No customer found with ID '{customer_id}'.")

    if user.role_name == "employee" and customer.assigned_to not in (None, user.id):
        raise HTTPException(status_code=403,
                            detail="This customer is assigned to another employee.")

    prediction = (db.query(CustomerPrediction)
                  .filter(CustomerPrediction.customer_id == customer_id,
                          CustomerPrediction.is_current.is_(True))
                  .order_by(CustomerPrediction.created_at.desc()).first())
    state = db.query(ContactState).filter(
        ContactState.customer_id == customer_id).first()

    history = (db.query(OutreachRecord, User)
               .outerjoin(User, User.id == OutreachRecord.employee_id)
               .filter(OutreachRecord.customer_id == customer_id)
               .order_by(OutreachRecord.created_at.desc()).limit(50).all())

    followups = (db.query(FollowUp)
                 .filter(FollowUp.customer_id == customer_id)
                 .order_by(FollowUp.due_date.asc()).all())

    peers = db.query(
        func.avg(Customer.total_mins), func.avg(Customer.total_charge),
        func.avg(Customer.total_calls), func.avg(Customer.account_length),
    ).first() or (0, 0, 0, 0)

    return {
        "profile": {
            "customer_id": customer.customer_id,
            "phone_masked": customer.phone_masked,
            "segment": customer.segment,
            "area_code": customer.area_code,
            "account_length": customer.account_length,
            "tenure_label": f"{customer.account_length // 12}y {customer.account_length % 12}m",
            "international_plan": customer.international_plan,
            "voice_mail_plan": customer.voice_mail_plan,
            "vmail_message": customer.vmail_message,
            "custserv_calls": customer.custserv_calls,
            "total_mins": round(customer.total_mins, 1),
            "total_calls": customer.total_calls,
            "total_charge": round(customer.total_charge, 2),
            "avg_mins_per_call": round(customer.avg_mins_per_call, 2),
            "intl_usage_ratio": round(customer.intl_usage_ratio, 4),
            "service_call_ratio": round(customer.service_call_ratio, 4),
            "day_mins": customer.day_mins, "day_calls": customer.day_calls,
            "day_charge": customer.day_charge,
            "eve_mins": customer.eve_mins, "eve_calls": customer.eve_calls,
            "eve_charge": customer.eve_charge,
            "night_mins": customer.night_mins, "night_calls": customer.night_calls,
            "night_charge": customer.night_charge,
            "intl_mins": customer.intl_mins, "intl_calls": customer.intl_calls,
            "intl_charge": customer.intl_charge,
            "assigned_to": customer.assigned_to,
            "current_plan": ("Premium bundle" if customer.voice_mail_plan
                             and customer.international_plan
                             else "Voicemail add-on" if customer.voice_mail_plan
                             else "International add-on" if customer.international_plan
                             else "Base plan"),
        },
        "prediction": _prediction_payload(prediction),
        "contact": contact_status(state),
        "outreach_history": [
            {"id": r.id, "status": r.status, "outcome": r.outcome,
             "channel": r.channel, "offer_presented": r.offer_presented,
             "notes": r.notes, "employee": u.full_name if u else "System",
             "contacted_at": r.contacted_at, "created_at": r.created_at}
            for r, u in history
        ],
        "followups": [
            {"id": f.id, "customer_id": f.customer_id, "due_date": f.due_date,
             "reason": f.reason, "completed": f.completed,
             "overdue": (not f.completed and f.due_date < date.today())}
            for f in followups
        ],
        "usage_breakdown": [
            {"period": "Day", "minutes": customer.day_mins,
             "calls": customer.day_calls, "charge": customer.day_charge},
            {"period": "Evening", "minutes": customer.eve_mins,
             "calls": customer.eve_calls, "charge": customer.eve_charge},
            {"period": "Night", "minutes": customer.night_mins,
             "calls": customer.night_calls, "charge": customer.night_charge},
            {"period": "International", "minutes": customer.intl_mins,
             "calls": customer.intl_calls, "charge": customer.intl_charge},
        ],
        "peer_comparison": [
            {"metric": "Total minutes", "customer": round(customer.total_mins, 1),
             "average": round(float(peers[0] or 0), 1)},
            {"metric": "Monthly spend", "customer": round(customer.total_charge, 2),
             "average": round(float(peers[1] or 0), 2)},
            {"metric": "Total calls", "customer": customer.total_calls,
             "average": round(float(peers[2] or 0), 1)},
            {"metric": "Tenure (months)", "customer": customer.account_length,
             "average": round(float(peers[3] or 0), 1)},
        ],
    }


@router.patch("/{customer_id}")
def update_customer_status(customer_id: str, payload: CustomerStatusUpdate,
                           request: Request, db: Session = Depends(get_db),
                           user: User = Depends(require_permissions("outreach:record"))):
    """Move a customer out of the active weekly queue without changing UI layout."""
    customer = db.query(Customer).filter(Customer.customer_id == customer_id).first()
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found.")
    if user.role_name == "employee" and customer.assigned_to not in (None, user.id):
        raise HTTPException(status_code=403,
                            detail="This customer is assigned to another employee.")

    state = db.query(ContactState).filter(ContactState.customer_id == customer_id).first()
    if state is None:
        state = ContactState(customer_id=customer_id, contact_count=0)
        db.add(state)
    state.outreach_status = payload.outreach_status

    write_audit(db, user, "update_outreach_status", "customer", customer_id,
                {"outreach_status": payload.outreach_status},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return {"customer_id": customer_id, "outreach_status": state.outreach_status,
            "message": "Customer outreach status updated."}


def _prediction_payload(p: CustomerPrediction | None) -> dict | None:
    if not p:
        return None
    return {
        "customer_id": p.customer_id,
        "prediction": p.prediction_label,
        "probability": round(p.upsell_probability, 4),
        "confidence": p.confidence,
        "rule_upsell_score": p.rule_upsell_score,
        "rule_upsell_category": p.rule_upsell_category,
        "opportunity_score": round(p.opportunity_score, 1),
        "priority": p.priority,
        "score_components": p.score_components or {},
        "top_factors": p.top_factors or [],
        "retention_status": p.retention_status,
        "retention_reasons": p.retention_reasons or [],
        "churn_probability": p.churn_probability,
        "recommended_offer": p.recommended_offer,
        "recommended_action": p.recommended_action,
        "recommendation_reason": p.recommendation_reason,
        "model_version": p.model_version,
        "scored_at": p.created_at,
    }


@router.post("/assign", response_model=MessageResponse)
def assign_customers(payload: AssignRequest, request: Request,
                     db: Session = Depends(get_db),
                     user: User = Depends(require_permissions("customers:assign"))):
    if user.role_name not in (ADMIN, MANAGER):
        raise HTTPException(status_code=403,
                            detail="Only managers and administrators may assign customers.")
    employee = db.query(User).filter(User.id == payload.employee_id).first()
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found.")

    updated = (db.query(Customer)
               .filter(Customer.customer_id.in_(payload.customer_ids))
               .update({Customer.assigned_to: employee.id}, synchronize_session=False))
    write_audit(db, user, "assign_customers", "customer", "",
                {"count": updated, "employee": employee.username},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return MessageResponse(
        message=f"Assigned {updated} customer(s) to {employee.full_name or employee.username}.")


@router.post("/assign-batch")
def assign_upload_batch(payload: BatchAssignmentRequest, request: Request,
                        db: Session = Depends(get_db),
                        user: User = Depends(require_permissions("customers:assign"))):
    """Fairly distribute each priority band from one upload across employees."""
    if user.role_name not in (ADMIN, MANAGER):
        raise HTTPException(status_code=403,
                            detail="Only managers and administrators may assign customers.")
    employees = (db.query(User).filter(User.id.in_(payload.employee_ids),
                                       User.is_active.is_(True)).all())
    if len(employees) != len(set(payload.employee_ids)):
        raise HTTPException(status_code=422, detail="One or more selected employees are unavailable.")
    employee_ids = [employee.id for employee in employees]
    # Preserve the order chosen in the UI for predictable round-robin results.
    employee_ids.sort(key=payload.employee_ids.index)

    assigned_by_employee = {employee.id: {"High": 0, "Medium": 0, "Low": 0}
                            for employee in employees}
    total = 0
    rotation_offset = 0
    for priority in ("High", "Medium", "Low"):
        customers = (db.query(Customer)
                     .join(CustomerPrediction,
                           (CustomerPrediction.customer_id == Customer.customer_id)
                           & (CustomerPrediction.is_current.is_(True)))
                     .join(ContactState, ContactState.customer_id == Customer.customer_id)
                     .filter(Customer.upload_batch_id == payload.upload_batch_id,
                             Customer.assigned_to.is_(None),
                             ContactState.outreach_status == "PENDING",
                             CustomerPrediction.priority == priority)
                     .order_by(CustomerPrediction.opportunity_score.desc(), Customer.id.asc()).all())
        for index, customer in enumerate(customers):
            employee_id = employee_ids[(rotation_offset + index) % len(employee_ids)]
            customer.assigned_to = employee_id
            assigned_by_employee[employee_id][priority] += 1
            total += 1
        rotation_offset = (rotation_offset + len(customers)) % len(employee_ids)

    write_audit(db, user, "auto_assign_upload_batch", "upload_batch", payload.upload_batch_id,
                {"employees": employee_ids, "assigned": total,
                 "by_priority": assigned_by_employee},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return {
        "message": f"Assigned {total} pending customers fairly across {len(employee_ids)} employee(s).",
        "assigned": total,
        "employees": [
            {"employee_id": employee.id,
             "employee": employee.full_name or employee.username,
             "high": assigned_by_employee[employee.id]["High"],
             "medium": assigned_by_employee[employee.id]["Medium"],
             "low": assigned_by_employee[employee.id]["Low"],
             "total": sum(assigned_by_employee[employee.id].values())}
            for employee in employees
        ],
    }


@router.post("/assign-pending-workload")
def assign_pending_workload(payload: FairAssignmentRequest, request: Request,
                            db: Session = Depends(get_db),
                            user: User = Depends(require_permissions("customers:assign"))):
    """Rebalance all pending customers, including customers assigned previously.

    Each priority band is independently round-robined, which gives every selected
    employee an equal mix of High, Medium and Low work (difference at most one).
    Contacted and otherwise completed work is intentionally left untouched.
    """
    if user.role_name not in (ADMIN, MANAGER):
        raise HTTPException(status_code=403,
                            detail="Only managers and administrators may assign customers.")
    employees = (db.query(User).filter(User.id.in_(payload.employee_ids),
                                       User.is_active.is_(True)).all())
    if len(employees) != len(set(payload.employee_ids)):
        raise HTTPException(status_code=422, detail="One or more selected employees are unavailable.")
    employee_ids = sorted((employee.id for employee in employees), key=payload.employee_ids.index)
    assigned_by_employee = {employee.id: {"High": 0, "Medium": 0, "Low": 0}
                            for employee in employees}
    total = 0
    rotation_offset = 0
    for priority in ("High", "Medium", "Low"):
        customers = (db.query(Customer)
                     .join(CustomerPrediction,
                           (CustomerPrediction.customer_id == Customer.customer_id)
                           & (CustomerPrediction.is_current.is_(True)))
                     .join(ContactState, ContactState.customer_id == Customer.customer_id)
                     .filter(ContactState.outreach_status == "PENDING",
                             CustomerPrediction.priority == priority)
                     .order_by(CustomerPrediction.opportunity_score.desc(), Customer.id.asc()).all())
        for index, customer in enumerate(customers):
            employee_id = employee_ids[(rotation_offset + index) % len(employee_ids)]
            customer.assigned_to = employee_id
            assigned_by_employee[employee_id][priority] += 1
            total += 1
        rotation_offset = (rotation_offset + len(customers)) % len(employee_ids)

    write_audit(db, user, "rebalance_pending_workload", "customer", "pending",
                {"employees": employee_ids, "assigned": total,
                 "by_priority": assigned_by_employee},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return {
        "message": f"Rebalanced {total} pending customers across {len(employee_ids)} employee(s).",
        "assigned": total,
        "employees": [
            {"employee_id": employee.id,
             "employee": employee.full_name or employee.username,
             "high": assigned_by_employee[employee.id]["High"],
             "medium": assigned_by_employee[employee.id]["Medium"],
             "low": assigned_by_employee[employee.id]["Low"],
             "total": sum(assigned_by_employee[employee.id].values())}
            for employee in employees
        ],
    }
