"""/api/users, /api/audit and /api/settings - admin surface."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from app.auth.deps import require_permissions, write_audit
from app.auth.security import hash_password
from app.database.session import get_db
from app.ml.predictor import get_predictor
from app.models.entities import (
    AuditLog, BusinessRule, Customer, Role, User,
)
from app.schemas.schemas import (
    BusinessRuleUpdate, MessageResponse, UserCreate, UserOut,
)

router = APIRouter(tags=["admin"])


# ===========================================================================
# Users
# ===========================================================================
@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db),
               _: User = Depends(require_permissions("users:manage"))):
    return [UserOut(id=u.id, username=u.username, email=u.email,
                    full_name=u.full_name, role=u.role_name,
                    is_active=u.is_active, last_login=u.last_login)
            for u in db.query(User).order_by(User.created_at.desc()).all()]


@router.get("/users/employees", response_model=list[UserOut])
def list_employees(db: Session = Depends(get_db),
                   _: User = Depends(require_permissions("customers:assign"))):
    """Assignment dropdown - managers need this without full user management."""
    users = (db.query(User).join(Role)
             .filter(Role.name.in_(["employee", "analyst"]),
                     User.is_active.is_(True)).all())
    return [UserOut(id=u.id, username=u.username, email=u.email,
                    full_name=u.full_name, role=u.role_name,
                    is_active=u.is_active, last_login=u.last_login) for u in users]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(payload: UserCreate, request: Request, db: Session = Depends(get_db),
                admin: User = Depends(require_permissions("users:manage"))):
    if db.query(User).filter(User.username == payload.username).first():
        raise HTTPException(status_code=409, detail="That username is already taken.")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status_code=409, detail="That email is already registered.")

    role = db.query(Role).filter(Role.name == payload.role).first()
    if not role:
        raise HTTPException(status_code=422, detail=f"Unknown role '{payload.role}'.")

    user = User(username=payload.username, email=payload.email,
                full_name=payload.full_name or payload.username,
                hashed_password=hash_password(payload.password),
                role_id=role.id, is_active=True)
    db.add(user)
    db.flush()
    write_audit(db, admin, "create_user", "user", user.username,
                {"role": payload.role},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return UserOut(id=user.id, username=user.username, email=user.email,
                   full_name=user.full_name, role=payload.role,
                   is_active=user.is_active, last_login=None)


@router.patch("/users/{user_id}/status", response_model=MessageResponse)
def set_user_status(user_id: int, is_active: bool, db: Session = Depends(get_db),
                    admin: User = Depends(require_permissions("users:manage"))):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    if user.id == admin.id and not is_active:
        raise HTTPException(status_code=400,
                            detail="You cannot deactivate your own account.")
    user.is_active = is_active
    write_audit(db, admin, "set_user_status", "user", user.username,
                {"is_active": is_active}, commit=False)
    db.commit()
    return MessageResponse(
        message=f"{user.username} is now {'active' if is_active else 'deactivated'}.")


# ===========================================================================
# Audit
# ===========================================================================
@router.get("/audit")
def audit_log(action: str | None = None, entity_id: str | None = None,
              page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
              db: Session = Depends(get_db),
              _: User = Depends(require_permissions("audit:view"))):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action)
    if entity_id:
        query = query.filter(AuditLog.entity_id == entity_id)
    total = query.count()
    rows = (query.order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size).limit(page_size).all())
    return {
        "items": [{"id": r.id, "username": r.username, "action": r.action,
                   "entity_type": r.entity_type, "entity_id": r.entity_id,
                   "detail": r.detail, "ip_address": r.ip_address,
                   "created_at": r.created_at} for r in rows],
        "total": total, "page": page, "page_size": page_size,
    }


# ===========================================================================
# Business rules (spec section 6 - weights live in the backend)
# ===========================================================================
@router.get("/settings/rules")
def get_rules(db: Session = Depends(get_db),
              _: User = Depends(require_permissions("dashboard:view"))):
    rules = db.query(BusinessRule).all()
    return {"rules": [{"key": r.key, "value": r.value,
                       "description": r.description, "updated_at": r.updated_at}
                      for r in rules]}


@router.put("/settings/rules", response_model=MessageResponse)
def update_rules(payload: BusinessRuleUpdate, request: Request,
                 db: Session = Depends(get_db),
                 user: User = Depends(require_permissions("rules:configure"))):
    rule = db.query(BusinessRule).filter(BusinessRule.key == payload.key).first()
    if not rule:
        raise HTTPException(status_code=404, detail=f"Unknown rule '{payload.key}'.")

    if payload.key == "opportunity_weights":
        total = sum(float(v) for v in payload.value.values())
        if abs(total - 1.0) > 0.01:
            raise HTTPException(
                status_code=422,
                detail=f"Opportunity weights must sum to 1.0 (received {total:.2f}).")

    rule.value = payload.value
    rule.updated_by = user.id
    db.flush()

    # Rebind the live scorer so the change takes effect immediately.
    all_rules = {r.key: r.value for r in db.query(BusinessRule).all()}
    get_predictor().apply_business_rules(all_rules)

    write_audit(db, user, "update_business_rule", "business_rule", payload.key,
                {"value": payload.value},
                ip=request.client.host if request.client else "", commit=False)
    db.commit()
    return MessageResponse(
        message=f"Updated '{payload.key}'. New scores apply from the next scoring run.")


# ===========================================================================
# Alerts derived from live data
# ===========================================================================
@router.get("/alerts")
def alerts(db: Session = Depends(get_db),
           user: User = Depends(require_permissions("dashboard:view"))):
    """Alert centre computed from the database, not a static list."""
    from datetime import date

    from sqlalchemy import func

    from app.models.entities import ContactState, CustomerPrediction, FollowUp

    high_uncontacted = (db.query(func.count(CustomerPrediction.id))
                        .outerjoin(ContactState,
                                   ContactState.customer_id == CustomerPrediction.customer_id)
                        .filter(CustomerPrediction.is_current.is_(True),
                                CustomerPrediction.priority == "High",
                                (ContactState.contact_count.is_(None))
                                | (ContactState.contact_count == 0))
                        .scalar() or 0)
    overdue = (db.query(func.count(FollowUp.id))
               .filter(FollowUp.completed.is_(False),
                       FollowUp.due_date < date.today()).scalar() or 0)
    retention = (db.query(func.count(CustomerPrediction.id))
                 .filter(CustomerPrediction.is_current.is_(True),
                         CustomerPrediction.retention_status == "High Risk")
                 .scalar() or 0)
    unassigned = (db.query(func.count(Customer.id))
                  .filter(Customer.assigned_to.is_(None)).scalar() or 0)

    items = []
    if high_uncontacted:
        items.append({"level": "high", "category": "opportunity",
                      "title": f"{high_uncontacted} high opportunities require attention",
                      "message": "These customers are top of the queue and have never been contacted.",
                      "link": "/outreach?priority=High&outreach_status=New"})
    if overdue:
        items.append({"level": "warning", "category": "followup",
                      "title": f"{overdue} follow-ups are overdue",
                      "message": "Overdue follow-ups reduce conversion sharply.",
                      "link": "/outreach?tab=followups"})
    if retention:
        items.append({"level": "warning", "category": "retention",
                      "title": f"{retention} customers are flagged Retention First",
                      "message": "Do not upsell these accounts until the service issue is resolved.",
                      "link": "/outreach?retention=High+Risk"})
    if unassigned and user.role_name in ("admin", "manager"):
        items.append({"level": "info", "category": "assignment",
                      "title": f"{unassigned} customers are unassigned",
                      "message": "Assign them so they appear in an employee's queue.",
                      "link": "/explorer"})

    order = {"high": 0, "warning": 1, "info": 2}
    items.sort(key=lambda a: order.get(a["level"], 3))
    return {"alerts": items, "count": len(items)}
